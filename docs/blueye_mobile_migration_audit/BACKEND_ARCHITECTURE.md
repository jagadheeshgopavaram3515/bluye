# Blueye Backend Architecture Audit

**Document ID:** `AUDIT-ARCH-003`  
**Date:** November 2026  
**Auditor:** Senior Software Architect & Python Backend Engineer  
**Scope:** Deep-dive audit of the Python backend structure, threading model, background workers, and service decoupling.

---

## 1. Backend Overview & Entry Points

The backend is built in **Python 3.10 / 3.11** using **FastAPI** (`0.110+`) and **Uvicorn** (`0.29+`). It exhibits a dual-mode entry point architecture:

```
                                  [Backend Root]
                                         │
                 ┌───────────────────────┴───────────────────────┐
                 ▼                                               ▼
         Desktop Entrypoint                              API Server Entrypoint
        `backend/main.py`                              `backend/api_server.py`
                 │                                               │
      ┌──────────┴──────────┐                                    ▼
      ▼                     ▼                       `backend/api/fastapi_app.py`
 Tkinter GUI           Console CLI                               │
(local mic/spk)       (text terminal)             ┌──────────────┼──────────────┐
                                                  ▼              ▼              ▼
                                              REST APIs     WebSockets     Background
                                              (/chat,/tts) (/ws/chat,etc)    Workers
```

### Entry Point Comparison
1. **`backend/main.py` (Desktop / Raspberry Pi Kiosk Mode):**
   - Instantiates a local `Bus()` coordination object.
   - Spawns local audio capture threads (`AudioInputService` using PyAudio/sounddevice) and local audio output threads (`TTSService`).
   - If `DEMO_MODE=false`, launches a Tkinter GUI window (`assistant/gui/app.py`).
   - If `DEMO_MODE=true`, launches `ConsoleInputService` for CLI testing.
   - *Relevance to Mobile:* **Deprecated for mobile cloud deployment.** Local PyAudio and Tkinter are not needed when the phone is the audio terminal.

2. **`backend/api_server.py` (Production Cloud / Mobile Entry Point):**
   - Pure headless server: invokes `uvicorn.run("api.fastapi_app:app", host="0.0.0.0", port=8080)`.
   - Mounts the full FastAPI application defined in `backend/api/fastapi_app.py`.
   - Starts all background workers and lifecycle watchdogs on FastAPI startup (`@app.on_event("startup")`).
   - *Relevance to Mobile:* **This is the exact entry point to be deployed to the cloud.**

---

## 2. Source Directory Breakdown

| Directory Path | Role / Domain | Key Modules | Coupling to Frontend |
|---|---|---|---|
| `backend/api/` | HTTP & WebSocket presentation layer | `fastapi_app.py`, `websocket.py`, `dashboard.py`, `mobile_gps.py`, `phone_bridge.py`, `speech_bridge.py`, `trace.py` | None. Pure JSON/binary API contracts. |
| `backend/assistant/audio/` | Desktop audio I/O & VAD | `capture.py`, `vad.py`, `aec.py` | None. Only used by `main.py`. |
| `backend/assistant/commands/` | Deterministic system command handlers | `handlers.py` | None. |
| `backend/assistant/core/` | Core orchestration & event bus | `events.py` (`Bus`), `pipeline.py`, `health.py`, `backchannel.py`, `humanizer.py`, `log.py` | None. |
| `backend/assistant/events/` | Background intelligence event bus (V2) | `dispatcher.py` (`EventDispatcher`), `events.py`, `bootstrap.py` | None. Pure Python in-memory pub-sub. |
| `backend/assistant/llm/` | LLM communication & key failover | `gemini.py` (`GeminiClient`), `gemini_keys.py`, `gemini_registry.py` | None. Pure client library wrapper. |
| `backend/assistant/memory/` | Memory Intelligence V2 & storage | `schema.py`, `understanding.py`, `canonical_worker.py`, `lifecycle.py`, `graph.py`, `routines.py`, `vector_index.py`, `embeddings.py`, `engine.py`, `store.py` | None. Self-contained persistence. |
| `backend/assistant/realtime/` | Internet web search & RAG | `manager.py`, `providers.py`, `extractor.py`, `cache.py`, `sanitize.py` | None. |
| `backend/assistant/reminders/`| Reminder scheduling & routine nudges | `companion.py`, `scheduler.py` | None. |
| `backend/assistant/stt/` | Speech-to-text engines | `recognizer.py` (Whisper), `cloud.py` (Gemini Multimodal STT) | None. |
| `backend/assistant/tools/` | Desktop OS / browser tools | `executor.py`, `apps.py`, `browser.py`, `files.py` | Inapplicable to cloud/mobile. Can be disabled. |
| `backend/assistant/tts/` | Text-to-speech synthesis | `engine.py` (Edge-TTS + Piper), `service.py` | None. |
| `backend/navigation/` | Routing, geocoding, & GPS tracking | `route_manager.py`, `route_engine.py`, `geocoder.py`, `place_search.py`, `personal_places.py`, `place_worker.py`, `destination_resolver.py` | None. Emits standard GeoJSON/JSON snapshots. |
| `backend/bluye/` | Vehicle emotion & legacy state helpers | `dragon_emotion.py`, `telemetry.py` | None. |

---

## 3. Threading, Asyncio, & Concurrency Architecture

The backend combines Python's `asyncio` event loop (driving FastAPI and WebSockets) with background `threading.Thread` instances (for CPU-bound and blocking tasks).

```
┌────────────────────────────────────────────────────────────────────────┐
│                   Python 3.11 Single Process Space                     │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    Asyncio Main Event Loop                       │  │
│  │   - Uvicorn HTTP Server                                          │  │
│  │   - /ws/chat WebSocket Handler (Streaming voice/text)           │  │
│  │   - /ws/dashboard WebSocket Handler (State broadcast)            │  │
│  │   - /ws/mobile WebSocket Handler (GPS ingestion & phone bridge)  │  │
│  │   - async watchdog: dashboard.run_watchdog()                     │  │
│  │   - async watchdog: route_manager.run_monitoring_loop() (2s)     │  │
│  │   - async watchdog: run_reminder_loop() (30s)                    │  │
│  └──────────┬───────────────────────────┬───────────────────────────┘  │
│             │                           │                              │
│             ▼                           ▼                              │
│  ┌──────────────────────┐   ┌───────────────────────────────────────┐  │
│  │  asyncio.to_thread   │   │       Dedicated Daemon Threads        │  │
│  │  - Gemini streaming  │   │  1. EventDispatcher Thread (Queue)    │  │
│  │  - Edge-TTS synth    │   │  2. CanonicalMemoryWorker Thread      │  │
│  │  - ORS HTTP requests │   │  3. HealthMonitor Supervision Thread  │  │
│  │  - Nominatim geocode │   │  4. Gemini Audio STT ThreadPool       │  │
│  └──────────────────────┘   └───────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────┘
```

### Detailed Thread Breakdown
1. **Asyncio Event Loop:**
   - Handles network I/O, WebSocket connections, client pings, JSON serialization.
   - Long-running blocking calls (such as `GeminiClient.stream()` and `requests.post()` in OpenRouteService) are explicitly offloaded to worker threads via `asyncio.to_thread` or `ThreadPoolExecutor` so the WebSocket connection never starves or drops.
2. **`EventDispatcher` Thread (`backend/assistant/events/dispatcher.py`):**
   - High-performance, priority-queued in-memory event bus.
   - Decouples turn completion from memory extraction: `publish_conversation_finished()` pushes an event and returns immediately (zero latency impact on the voice turn).
3. **`CanonicalMemoryWorker` Thread (`backend/assistant/memory/canonical_worker.py`):**
   - Consumes `MemoryUnderstoodEvent` items asynchronously.
   - Writes versioned history to `canonical_memories.json`, updates `memory_graph.json`, and indexes embeddings in `semantic.npy`.
4. **`HealthMonitor` Thread (`backend/assistant/core/health.py`):**
   - Heartbeats registered services every 15 seconds. If a background worker dies from an unhandled exception, it auto-recovers the service.

---

## 4. State Management Singletons

The backend holds in-memory singletons protected by `threading.Lock`:

1. **`dashboard` (`backend/api/dashboard.py`):**
   - Central repository for current kiosk/assistant state: `state` (idle/listening/thinking/speaking), `emotion`, `mode` (normal/beast), `reply`, `navigation`, `speed`, `fuel`, `battery`.
   - Provides `dashboard.subscribe()` returning an `asyncio.Queue` for WebSocket fan-out.
2. **`mobile_gps` (`backend/api/mobile_gps.py`):**
   - Holds latest GPS fix received from the phone: `latitude`, `longitude`, `speed`, `heading`, `accuracy`, `last_update`.
   - Marks connection as timed out if no update is received for `MOBILE_GPS_TIMEOUT_SECONDS` (default: 20s).
3. **`phone_bridge` (`backend/api/phone_bridge.py`):**
   - Correlates Pi-to-phone commands (`c1`, `c2`, etc.) with asynchronous `asyncio.Future` instances awaiting `command_result` from the phone.
4. **`speech_bridge` (`backend/api/speech_bridge.py`):**
   - Holds reference to active conversation speaker. Allows background workers (e.g., routine reminder nudges) to speak without interrupting active turns.
5. **`route_manager` (`backend/navigation/route_manager.py`):**
   - Holds active `Route` object, calculates road deviations, triggers reroutes.

---

## 5. Independence from Next.js

A comprehensive search of the entire backend codebase confirms:
- **Zero Next.js dependencies:** There are no imports of Next.js, Node.js packages, or React components.
- **Zero browser cookie / session dependencies:** The backend is completely stateless with respect to sessions. No cookie parsers or browser-only auth headers exist.
- **No LocalStorage assumptions:** All state is either in-memory or persisted on the backend filesystem.
- **CORS is Permissive:** `fastapi_app.py:148-151` configures `allow_origins=["*"]`, `allow_methods=["*"]`, `allow_headers=["*"]`.
- **WebSocket Protocols are Pure JSON / Binary:** Any WebSocket client (Dart/Flutter, React, Python, or curl) can connect and communicate.

---

## 6. Required Backend Adjustments for Flutter & Cloud

Only **four minor, targeted adjustments** are required to transition the backend from desktop/kiosk to cloud/Flutter:

1. **Disable Desktop Tools in Cloud Configuration:**  
   Set `TOOLS_ENABLED=false` in `.env`. Desktop tools (launching local apps, controlling local desktop browsers) are meaningless on a cloud Linux VM and would fail without a GUI display.
2. **Provide Token/API Key Authentication (Optional but Recommended):**  
   Add a simple bearer token middleware (`X-Blueye-Token` or `Authorization: Bearer <token>`) so the public cloud IP does not allow unauthorized access to the user's Gemini quota or memory graph.
3. **Fix Unit Test Config Attributes:**  
   In `backend/assistant/config.py`, add default fallback constants for `MEMORY_PLACE_CONFIDENCE_THRESHOLD = 0.85` and `MEMORY_ROUTINE_CONFIDENCE_THRESHOLD = 0.80` to restore 100% test passing in `tests/test_memory_understanding.py`.
4. **Audio Format Negotiation:**  
   Ensure `/ws/chat` accepts standard 16-bit PCM integer chunks as well as float32, making mobile microphone encoding in Flutter simpler and lighter on CPU.
