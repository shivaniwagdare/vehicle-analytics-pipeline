# Real-Time Vehicle Analytics Pipeline

Live video -> vehicle detection -> tracking -> colour classification -> line-crossing count -> PostgreSQL -> React dashboard.

## Important note about DeepStream
The task specifies the NVIDIA DeepStream SDK, which needs an NVIDIA GPU. This project was built on a laptop with only
an Intel UHD 620 integrated GPU, so the **same pipeline stages are implemented on CPU** with YOLOv8 + ByteTrack + OpenCV.
The architecture is a 1:1 stage mapping, so each stage can be swapped for its DeepStream element on a GPU machine:

| DeepStream stage | This project |
|---|---|
| source + `nvstreammux` | `LatestFrameReader` (OpenCV, RTSP over TCP, drops old frames) |
| primary `nvinfer` (detector) | YOLOv8n (car, motorcycle, bus, truck) |
| `nvtracker` (NvDCF/SORT) | ByteTrack (ultralytics) - unique ID per vehicle |
| secondary `nvinfer` (colour) | `color_classifier.py` - HSV classifier on each vehicle crop, majority vote over frames |
| `nvdsanalytics` line crossing | `line_counter.py` - side-of-line test, each track ID counted once |
| probe + async DB insert | `db_writer.py` - queue + background thread -> PostgreSQL |

## Architecture
```
traffic.mp4 --FFmpeg--> MediaMTX (RTSP :8554 / HLS :8888)
                              |
                              v
              pipeline/vehicle_pipeline.py  (detect -> track -> colour -> line count)
                 |                         \
                 v                          v
        PostgreSQL (vehicle_events)     MJPEG live view :5001/stream
                 |                          |
        Flask API :5000 (/api/*)            |
                 |                          |
                 +---------> React dashboard :5173
```

## Prerequisites
- Docker Desktop (runs MediaMTX + PostgreSQL)
- Python 3.10 - 3.12
- Node.js 18+
- FFmpeg (`winget install Gyan.FFmpeg` on Windows)
- A traffic video, e.g. a free clip from Pexels, saved as `traffic.mp4`

## Run (5 terminals, from the project root)
```bash
# 0. one-time Python setup
python -m venv .venv && .venv\Scripts\activate        # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt

# 1. MediaMTX + PostgreSQL
docker compose up -d

# 2. publish the video as a looping RTSP "camera"  (verify in VLC: rtsp://localhost:8554/live)
scripts\publish_stream.bat traffic.mp4
# Linux/Mac: ffmpeg -re -stream_loop -1 -i traffic.mp4 -an -c:v libx264 -preset veryfast -tune zerolatency -pix_fmt yuv420p -f rtsp -rtsp_transport tcp rtsp://localhost:8554/live

# 3. vision pipeline (first run downloads yolov8n.pt)
python pipeline/vehicle_pipeline.py

# 4. REST API
python api/server.py

# 5. dashboard -> open http://localhost:5173
cd frontend && npm install && npm run dev
```


## Running everything inside Docker (no local Python/Node needed)
Useful on locked-down Windows laptops (Device Guard / Application Control can block local Python DLLs and .exe files).
```bash
# stream the video (FFmpeg also runs in Docker)
docker run --rm -v "%cd%":/config linuxserver/ffmpeg -re -stream_loop -1 -i /config/traffic.mp4 -an -vf scale=540:-2 -c:v libx264 -preset veryfast -tune zerolatency -pix_fmt yuv420p -f rtsp -rtsp_transport tcp rtsp://host.docker.internal:8554/live

# build + start MediaMTX, PostgreSQL, pipeline, API and dashboard
docker compose up -d --build
```
Dashboard: http://localhost:5173  |  Annotated live view: http://localhost:5001/stream  |  Logs: `docker compose logs -f pipeline`

## Pipeline configuration
`python pipeline/vehicle_pipeline.py --help`

| Option | Default | Meaning |
|---|---|---|
| `--source` | `rtsp://localhost:8554/live` | RTSP URL or a local video file |
| `--line` | `0,0.6,1,0.6` | counting line `x1,y1,x2,y2` as fractions of frame size (default: horizontal line at 60% height) |
| `--conf` | `0.35` | detection confidence threshold |
| `--imgsz` | `640` | inference size; use `480` for faster CPU |
| `--color-every` | `5` | re-classify colour every N frames per vehicle |
| `--no-db` | off | print events instead of inserting (test without PostgreSQL) |

Tune the line position so it crosses the road where vehicles pass. Direction `down` = crossed from the top/left side to the
bottom/right side of the line, `up` = the reverse.
Database connection is read from env var `DB_DSN` (default matches `docker-compose.yml`, host port 5433).

## Database schema (`db/init.sql`)
`vehicle_events(id, vehicle_id, vehicle_type, color, direction, confidence, event_time)`

## API
- `GET /api/summary` - total, counts by colour / type / direction
- `GET /api/events?limit=20` - most recent events
- `POST /api/reset` - clear the table (for clean demos)

## Troubleshooting
- Stream not opening: check VLC first; make sure step 2 is still running.
- Slow / laggy: use `--imgsz 480`; the reader drops old frames so delay does not build up.
- No counts: move the line with `--line` so vehicles actually cross it.
- Dashboard shows "API offline": start `api/server.py` and make sure `docker compose ps` shows postgres running.

## Known limitations
- Colour is rule-based (HSV), so it can be wrong in strong shadows, night footage or silver/white cars in glare.
- Track IDs restart on each pipeline run; each ID is counted once per run.
- Runs on CPU, so FPS depends on the laptop.
