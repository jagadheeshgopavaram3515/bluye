# Bluye Docker Report

Docker compatibility is **newly established** (Jarvis had no Docker setup). Three
files were created:

| File | Role |
|---|---|
| `docker/Dockerfile` | `python:3.11-slim` + audio/lxml system libs; installs `requirements-assistant.txt`; copies `backend/`; runs `main.py`. |
| `docker/docker-compose.yml` | builds the image, mounts `data/` (persistent brain+logs) and `models/` (ro), `restart: unless-stopped`, reserves WebSocket port 8765. |
| `.dockerignore` | excludes secrets (`.env`), runtime state (`data/*`), caches, `.git`, docs, frontend. |

## Build & run
```bash
# from repo root D:\Bluye
docker compose -f docker/docker-compose.yml up --build
```
Defaults to **`DEMO_MODE=true`** (headless, no microphone) so it runs anywhere
out of the box. State persists in `./data` across restarts.

## Image design notes
- **Layer caching:** requirements are installed before the code copy.
- **Secrets:** never baked in — supplied at runtime via `env_file: ../backend/.env`.
- **State:** lives only on the mounted `./data` volume (`DATA_DIR=/app/data`), so
  `memory_store`, `cache`, `logs` survive container recreation.
- **Models:** the 63 MB Piper voice is mounted read-only, not committed to the image layer if you prefer (currently copied via `backend/`; can be moved to a volume).

## Full voice stack in a container (Linux host)
Uncomment in `docker-compose.yml`:
```yaml
devices: ["/dev/snd:/dev/snd"]
group_add: ["audio"]
```
and set `DEMO_MODE=false`. On Windows/macOS, run the voice stack natively
(`run_bluye.bat`) — container audio passthrough isn't supported there.

## Memory embeddings
Memory uses **local-only** embeddings — `sentence-transformers` (all-MiniLM-L6-v2),
falling back to a built-in hash embedder. The model is **pre-baked into the image**
(see Dockerfile), so no runtime download and no network needed. Gemini is used for
conversation generation only, **never** for embeddings. On a RAM-tight Pi, set
`MEMORY_EMBED_BACKEND=hash` to skip loading the model entirely.

## Known gaps / TODO before production image
1. **Whisper model** (`faster-whisper`) downloads from Hugging Face on first run —
   pre-bake it into the image or mount a model cache for offline/Pi use.
2. **`requirements-assistant.txt`** still omits `piper-tts` (used when
   `TTS_BACKEND=piper`); `sentence-transformers` (memory embeddings) is now
   included. `faiss-cpu` stays optional (NumPy fallback gives identical results).
3. **Playwright** browser tools need `playwright install chromium` in the image if
   you want them inside the container (else they degrade gracefully).
4. For Raspberry Pi: build `--platform linux/arm64` (see Pi Readiness report).
