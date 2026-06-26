# Bluye backend API image.
# Build context = repo root (D:\Bluye). Build:
#   docker build -f docker/Dockerfile -t bluye-backend .
#
# For Raspberry Pi 5:
#   docker buildx build --platform linux/arm64 -f docker/Dockerfile -t bluye-backend .
FROM python:3.11-slim

# System libs needed by audio, lxml, ffmpeg, healthcheck curl, and Playwright deps.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libportaudio2 libsndfile1 ffmpeg \
        libxml2 libxslt1.1 \
        ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

# Build toolchain for source wheels such as webrtcvad and webrtc-audio-processing.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential gcc g++ make swig python3-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Docker-specific dependencies keep desktop requirements untouched while avoiding
# sentence-transformers -> torch -> CUDA/NVIDIA downloads.
COPY backend/requirements-docker.txt /app/requirements-docker.txt
RUN pip install --no-cache-dir -r /app/requirements-docker.txt

# Optional model baking for deployments that explicitly want semantic memory
# embeddings inside the image. Off by default so normal Docker builds stay
# CPU-safe and do not pre-download AI models.
ARG BAKE_MEMORY_MODEL=false
RUN if [ "$BAKE_MEMORY_MODEL" = "true" ]; then \
        pip install --no-cache-dir "sentence-transformers>=2.2" && \
        python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"; \
    fi

# Tcl/Tk runtime libs: some desktop modules import tkinter at module load.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libtk8.6 libtcl8.6 \
    && rm -rf /var/lib/apt/lists/*

# Copy the backend after dependency install for better layer caching.
COPY backend/ /app/backend/

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend \
    DATA_DIR=/app/data \
    DEMO_MODE=true \
    MEMORY_EMBED_BACKEND=hash \
    BLUYE_API_HOST=0.0.0.0 \
    BLUYE_API_PORT=8080

WORKDIR /app/backend
EXPOSE 8080
CMD ["python", "api_server.py"]
