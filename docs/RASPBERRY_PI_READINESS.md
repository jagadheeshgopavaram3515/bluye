# Raspberry Pi 5 Readiness Report

Target (per the Bluye design doc): **Raspberry Pi 5 (8 GB)**, 128 GB USB SSD,
ARM64, headless + 5-inch display, powered off the bike.

## Readiness summary

| Area | Status | Notes / action |
|---|---|---|
| Pure-Python engine | ✅ | Threads/Bus/asyncio-free core runs on ARM as-is |
| Reliability (health + recovery + resilience) | ✅ | Designed for unattended, days-long operation |
| Memory stack (JSON + vector + semantic) | ✅ | File-based; fine on SSD |
| STT (faster-whisper) | ⚠️ | **CPU only** on Pi — use `STT_MODEL_SIZE=tiny`/`base`, `STT_DEVICE=cpu`, `STT_CPU_THREADS=4`; consider `STT_ENABLE_PARTIALS=false` to cut load |
| TTS | ⚠️ | Prefer **Piper** (`TTS_BACKEND=piper`, local, no network) over Edge-TTS for offline/low-latency; Piper model already bundled |
| Embeddings (sentence-transformers → hash) | ⚠️ | **Local-only** (no Gemini): all-MiniLM-L6-v2 pre-baked in the image, falls back to hash. Heavy on Pi — set `MEMORY_EMBED_BACKEND=hash` if RAM/CPU constrained; `faiss-cpu` optional (NumPy fallback) |
| Realtime web / Gemini | ⚠️ | Needs intermittent internet (phone hotspot); already **degrades gracefully** offline |
| Audio I/O | ⚠️ | ALSA/PortAudio + Bluetooth helmet; in Docker pass `/dev/snd` |
| Docker | ⚠️ | Build `docker buildx --platform linux/arm64`; pre-bake whisper model |
| GPU/CUDA | ➖ | N/A on Pi — config auto-falls back to CPU |

## Memory pressure (8 GB budget)
- Dominated by: one whisper model (tiny ≈ 75 MB / base ≈ 145 MB int8) +
  sentence-transformers (~90 MB) + Python runtime.
- **Recommendations:** load a single small whisper model; use the `hash` embed
  backend instead of sentence-transformers if RAM is tight (embeddings are
  local-only — there is no Gemini embed path); working memory is already bounded
  (`MEMORY_WORKING_TURNS`); history is capped.

## CPU bottlenecks
- STT decode is the hot path (was the #1 latency source even on desktop CPU). On the
  Pi: smallest viable model, partials off, and let the LLM/realtime run async.
- Bike telemetry loop (future) at ~10 Hz and the 30 fps avatar push must stay off the
  STT core — give them their own threads (the Bus model already isolates them).

## Long-run stability
- HealthMonitor auto-restarts any dead thread (capped) → survives transient faults.
- `restart: unless-stopped` (compose) + `systemd` (bare-metal) for power-cycle resilience.
- Atomic JSON writes (`resilience.safe_json_dump`) protect state against power loss —
  important on a bike where ignition-off cuts power.

## Recommended Pi `.env` starting point
```
STT_DEVICE=cpu
STT_MODEL_SIZE=base
STT_CPU_THREADS=4
STT_ENABLE_PARTIALS=false
TTS_BACKEND=piper
PIPER_MODEL_PATH=models/en_GB-alan-medium.onnx
MEMORY_EMBED_BACKEND=hash
DATA_DIR=/app/data
```

**Verdict:** the engine is **Pi-ready in principle** (pure Python, resilient,
offline-degrading). The remaining work is environment tuning (model sizes, ARM
wheels, audio passthrough, pre-baked models) — no code changes required.
