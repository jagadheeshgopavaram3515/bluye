# Memory & Worker Resource Audit

- **Memory Intelligence V2 (`backend/assistant/memory/`):**
  - `schema.py` (`MemoryObject`, atomic `JSONStore`), `understanding.py` (regex/heuristics), `canonical_worker.py` (daemon thread), `lifecycle.py` (`canonical_memories.json`), `graph.py` (`memory_graph.json`), `vector_index.py` (`semantic.npy` + `semantic.meta.json`).
- **RAM Footprint:**
  - **Docker (`MEMORY_EMBED_BACKEND=hash`):** Measured **`60.72 MiB`** idle in `bluye-backend` (`docker stats`). Peak under active turns: **~180–300 MB**.
  - **With `sentence-transformers` (`all-MiniLM-L6-v2`) or `faster-whisper`:** **~800 MB – 1.4 GB** RAM.
  - **Minimum Safe VM:** **1 GB RAM** (only with `hash` embedder + `GeminiAudioSTT`); **Recommended:** **2 GB RAM** (`t4g.small` / `e2-small`) for headroom.
- **Serverless Compatibility:** Background threads (`EventDispatcher`, `CanonicalMemoryWorker`) and asyncio loops (`run_reminder_loop`, `run_monitoring_loop`) **cannot** run reliably in scale-to-zero serverless containers.
