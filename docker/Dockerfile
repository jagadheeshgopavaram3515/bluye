# Bluye backend image — proven Jarvis V2 engine, rebranded.
# Build context = repo root (D:\Bluye). Build:
#   docker build -f docker/Dockerfile -t bluye-backend .
#
# Targets x86_64 by default; for Raspberry Pi 5 build with:
#   docker buildx build --platform linux/arm64 -f docker/Dockerfile -t bluye-backend .
FROM python:3.11-slim

# System libs needed by audio (sounddevice/PortAudio), lxml, and Playwright deps.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libportaudio2 libsndfile1 ffmpeg \
        libxml2 libxslt1.1 \
        ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

# Build toolchain: webrtcvad and webrtc-audio-processing ship as source-only
# sdists and must be compiled at install time (C/C++ + SWIG bindings), so the
# slim base needs a compiler + headers before pip runs.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential gcc g++ make swig python3-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first for layer caching.
COPY backend/requirements-assistant.txt /app/requirements-assistant.txt
RUN pip install --no-cache-dir -r /app/requirements-assistant.txt

# Pre-bake the local memory-embedding model (all-MiniLM-L6-v2, ~90 MB) into the
# image so the container never downloads it at runtime — required for offline /
# Raspberry Pi use. Memory embeddings are local-only; Gemini is conversation-only.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

# Tcl/Tk runtime libs: main.py imports `tkinter` at module load (even headless
# DEMO_MODE), so the bundled _tkinter must be able to dlopen libtk/libtcl.
# Kept in its own layer after pip so the expensive compile/install stays cached.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libtk8.6 libtcl8.6 \
    && rm -rf /var/lib/apt/lists/*

# Copy the backend (engine + placeholders + model).
COPY backend/ /app/backend/

# Runtime state lives on a mounted volume (see docker-compose.yml).
ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend \
    DATA_DIR=/app/data \
    DEMO_MODE=true

# DEMO_MODE=true runs headless (no mic) — flip to false + pass an audio device
# (and a display) for the full voice stack. See docs/DOCKER.md.
WORKDIR /app/backend

# The default command is the UNCHANGED voice/CLI engine. The additive FastAPI
# surface (avatar frontend) is a SEPARATE process on port 8080 — start it by
# overriding the command, e.g.:
#   docker compose run --rm -p 8080:8080 bluye-backend python api_server.py
EXPOSE 8080
CMD ["python", "main.py"]
