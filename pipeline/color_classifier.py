"""Secondary classifier: vehicle colour from a cropped bounding box.

Mirrors the 'secondary nvinfer on vehicle crops' stage of the DeepStream design.
Uses HSV thresholds on the central part of the box (avoids road/background pixels).
"""
import cv2
import numpy as np

NAMES = ["black", "white", "gray", "red", "orange", "yellow", "green", "blue", "purple"]


def classify_color(crop_bgr):
    """Return a colour name for a BGR crop, or 'unknown' if the crop is too small."""
    if crop_bgr is None or crop_bgr.shape[0] < 12 or crop_bgr.shape[1] < 12:
        return "unknown"
    h, w = crop_bgr.shape[:2]
    roi = crop_bgr[int(h * 0.25):int(h * 0.75), int(w * 0.25):int(w * 0.75)]
    roi = cv2.resize(roi, (24, 24), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    H, S, V = hsv[:, 0], hsv[:, 1], hsv[:, 2]          # OpenCV: H 0-179, S/V 0-255
    # First matching condition wins, so order matters.
    conds = [
        V < 60,                          # black
        (S < 45) & (V >= 170),           # white
        S < 45,                          # gray / silver
        (H < 8) | (H >= 170),            # red
        H < 22,                          # orange
        H < 35,                          # yellow
        H < 85,                          # green
        H < 130,                         # blue
        H < 170,                         # purple
    ]
    labels = np.select(conds, np.arange(len(NAMES)), default=2)
    return NAMES[int(np.bincount(labels, minlength=len(NAMES)).argmax())]
