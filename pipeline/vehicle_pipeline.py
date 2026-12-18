"""Real-time vehicle analytics pipeline (CPU version).

Stage mapping to the DeepStream design:
  nvstreammux + source   -> LatestFrameReader (OpenCV RTSP reader, keeps only newest frame)
  primary nvinfer        -> YOLOv8 detector (cars, motorcycles, buses, trucks)
  nvtracker              -> ByteTrack (built into ultralytics) gives each vehicle a unique ID
  secondary nvinfer      -> classify_color() on every vehicle crop (HSV), voted over frames
  nvdsanalytics          -> LineCounter (line crossing, each ID counted once)
  probe + DB insert      -> EventWriter (async queue + PostgreSQL)
  bonus live view        -> MjpegServer streaming the annotated frames
"""
import argparse
import os
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")  # must be set before cv2 import
import cv2  # noqa: E402
from ultralytics import YOLO  # noqa: E402

from color_classifier import classify_color  # noqa: E402
from db_writer import EventWriter  # noqa: E402
from line_counter import LineCounter  # noqa: E402

VEHICLE_CLASSES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}   # COCO class ids


class LatestFrameReader(threading.Thread):
    """Reads the stream continuously and keeps only the newest frame, so a slow CPU
    drops frames instead of building up seconds of delay."""

    def __init__(self, source):
        super().__init__(daemon=True)
        self.source = source
        self.is_file = os.path.isfile(source)
        self.frame, self.seq = None, 0
        self.lock = threading.Lock()

    def run(self):
        while True:
            cap = cv2.VideoCapture(self.source)
            if not cap.isOpened():
                print(f"[reader] cannot open {self.source}, retrying in 2s")
                time.sleep(2)
                continue
            delay = 1.0 / (cap.get(cv2.CAP_PROP_FPS) or 25) if self.is_file else 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                with self.lock:
                    self.frame, self.seq = frame, self.seq + 1
                if delay:
                    time.sleep(delay)          # pace local files like a real camera
            cap.release()
            print("[reader] stream ended/lost, reconnecting...")
            time.sleep(1)

    def get(self):
        with self.lock:
            return self.frame, self.seq


class MjpegServer:
    """Tiny HTTP server: http://localhost:<port>/stream shows annotated frames (use as <img src>)."""

    def __init__(self, port):
        self.jpg, self.lock = None, threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path != "/stream":
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                try:
                    while True:
                        with outer.lock:
                            jpg = outer.jpg
                        if jpg:
                            self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                             + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                        time.sleep(0.06)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(("0.0.0.0", port), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def update(self, frame):
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
        if ok:
            with self.lock:
                self.jpg = buf.tobytes()


def parse_args():
    p = argparse.ArgumentParser(description="Real-time vehicle detection, tracking, colour and line counting")
    p.add_argument("--source", default="rtsp://localhost:8554/live", help="RTSP URL or local video file")
    p.add_argument("--model", default="yolov8n.pt", help="YOLO weights (auto-downloaded first time)")
    p.add_argument("--line", default="0,0.6,1,0.6", help="counting line x1,y1,x2,y2 as fractions of width/height")
    p.add_argument("--conf", type=float, default=0.35)
    p.add_argument("--imgsz", type=int, default=640, help="lower (e.g. 480) = faster on CPU")
    p.add_argument("--color-every", type=int, default=5, help="re-classify colour every N frames per vehicle")
    p.add_argument("--stream-port", type=int, default=5001)
    p.add_argument("--no-db", action="store_true", help="print events instead of writing to PostgreSQL")
    p.add_argument("--max-frames", type=int, default=0, help="stop after N frames (testing)")
    return p.parse_args()


def main():
    args = parse_args()
    lx1, ly1, lx2, ly2 = [float(v) for v in args.line.split(",")]

    model = YOLO(args.model)
    reader = LatestFrameReader(args.source)
    reader.start()
    writer = EventWriter(dry_run=args.no_db)
    writer.start()
    mjpeg = MjpegServer(args.stream_port)
    print(f"[pipeline] source={args.source}  live view: http://localhost:{args.stream_port}/stream")

    line = None
    colors = defaultdict(Counter)       # track_id -> colour votes
    last_seq, n = -1, 0
    try:
        while True:
            frame, seq = reader.get()
            if frame is None or seq == last_seq:
                time.sleep(0.005)
                continue
            last_seq, n = seq, n + 1
            h, w = frame.shape[:2]
            if line is None:
                line = LineCounter((int(lx1 * w), int(ly1 * h)), (int(lx2 * w), int(ly2 * h)))

            # primary detector + tracker in one call (persist=True keeps IDs across frames)
            res = model.track(frame, persist=True, tracker="bytetrack.yaml", classes=list(VEHICLE_CLASSES),
                              conf=args.conf, imgsz=args.imgsz, verbose=False)[0]

            if res.boxes is not None and res.boxes.id is not None:
                ids = res.boxes.id.int().cpu().tolist()
                boxes = res.boxes.xyxy.cpu().numpy().astype(int)
                clss = res.boxes.cls.int().cpu().tolist()
                confs = res.boxes.conf.cpu().tolist()
                for tid, (x1, y1, x2, y2), cls, conf in zip(ids, boxes, clss, confs):
                    x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)

                    # secondary classifier on the cropped vehicle box
                    if tid not in colors or n % args.color_every == 0:
                        colors[tid][classify_color(frame[y1:y2, x1:x2])] += 1
                    color = colors[tid].most_common(1)[0][0]

                    # line crossing -> DB event
                    direction = line.update(tid, ((x1 + x2) // 2, (y1 + y2) // 2))
                    if direction:
                        writer.submit({"vehicle_id": tid, "vehicle_type": VEHICLE_CLASSES[cls], "color": color,
                                       "direction": direction, "confidence": round(conf, 3),
                                       "event_time": datetime.now(timezone.utc)})

                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 220, 0), 2)
                    cv2.putText(frame, f"#{tid} {VEHICLE_CLASSES[cls]} {color}", (x1, max(15, y1 - 6)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 220, 0), 2)

            cv2.line(frame, line.p1, line.p2, (0, 255, 255), 2)
            cv2.putText(frame, f"Total: {len(line.counted)}  down: {line.totals['down']}  up: {line.totals['up']}",
                        (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
            mjpeg.update(frame)

            if args.max_frames and n >= args.max_frames:
                break
    except KeyboardInterrupt:
        pass
    finally:
        writer.stop()
        print(f"[pipeline] stopped. frames={n} counted={len(line.counted) if line else 0}")


if __name__ == "__main__":
    main()
