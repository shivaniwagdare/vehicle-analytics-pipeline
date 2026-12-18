# One image used by both the vision pipeline and the API (Linux, CPU only).
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
# CPU-only PyTorch (much smaller than the default CUDA build)
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Bake the YOLO weights into the image so start-up is instant
RUN python -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"
COPY pipeline ./pipeline
COPY api ./api
