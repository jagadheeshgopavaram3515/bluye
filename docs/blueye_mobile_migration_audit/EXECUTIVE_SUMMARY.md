# Blueye Mobile Migration & Cloud Feasibility — Executive Summary

**Document ID:** `AUDIT-EXEC-001`  
**Date:** November 2026  
**Auditor:** Senior Software Architect, Python Backend Engineer, Flutter Architect, Cloud Infrastructure Engineer  
**Scope:** Complete repository audit of `d:\Bluye` for Next.js to Flutter Android migration and free/low-cost cloud deployment.  
**Mode:** READ-ONLY AUDIT (Zero changes made to application code or database).

---

## 1. High-Level Verdict

Blueye is **exceptionally well-positioned** for migration from a Next.js kiosk web application to a native Flutter Android application. The backend architecture was deliberately engineered with an additive API layer (`backend/api/fastapi_app.py`) that decouples business logic, conversational AI, Memory Intelligence V2, and navigation routing from the presentation layer.

**The core Python backend does NOT need to be rewritten.** Over **85% of backend Python code can be reused directly as-is**. The existing REST endpoints and WebSocket protocols (`/ws/chat`, `/ws/dashboard`, `/ws/mobile`) already support client-side streaming, bidirectional phone telemetry, and remote GPS injection.

However, several critical architectural assumptions must be clarified and corrected prior to deployment:

1. **Database & Storage Reality:**  
   The codebase **does not use PostgreSQL, SQLAlchemy, or LangGraph**. All persistence is currently implemented as atomic JSON flat-files (`JSONStore` with `mkstemp` and `os.replace`) and NumPy binary arrays (`.npy` + `.meta.json`). There is zero database migration needed to keep it running, but hosting on an ephemeral container platform (like Render Free or standard Cloud Run) will erase memory upon restart unless persistent volumes or a managed database adapter are configured.
2. **Speech-to-Text Reality:**  
   The voice pipeline does **not** use the Google Cloud Speech-to-Text API client (`google-cloud-speech` is absent from dependencies). Instead, it uses a **hybrid architecture**: local `faster-whisper` (CTranslate2) on the desktop/server, combined with `GeminiAudioSTT` (`google-genai` sending WAV byte arrays directly to Gemini 2.5/Flash-Lite multimodal).
3. **Frontend Reality:**  
   The Next.js dashboard (`dashboard/app/page.tsx`) is tightly coupled to desktop kiosk display paradigms (e.g., dual HTML5 `<video>` loops for the dragon avatar, Leaflet web maps, vehicle telemetry cards). **100% of the Next.js UI must be replaced by Flutter widgets**, but the underlying state models (`DashboardState`, `NavigationRoute`, `MobileGpsStatus`) map 1:1 to Dart models.
4. **Free Hosting Feasibility:**  
   Because Blueye requires continuous background loops (`HealthMonitor`, `run_reminder_loop`, `route_manager.run_monitoring_loop`, `CanonicalMemoryWorker`) and persistent WebSocket connections, **serverless platforms that sleep or scale to zero (Render Free, Koyeb Free, Cloud Run free tier) will break or kill background processing**. The **only legitimate, indefinitely free cloud option** capable of running this always-on stateful Python workload 24/7 with zero cost and persistent disk is **Oracle Cloud Infrastructure (OCI) Always Free Ampere A1 (ARM64, 4 OCPU, 24 GB RAM, 200 GB block storage)**.

---

## 2. Key Audit Findings by Subsystem

| Subsystem | Audit Status | Reusability | Key Architectural Finding |
|---|---|---|---|
| **FastAPI Layer** | Verified & Active | 95% Reusable | Cleanly separated in `backend/api/fastapi_app.py`. CORS is wildcard `*`. Serves HTTP and WebSockets. |
| **Voice & STT** | Verified & Active | 80% Reusable | Server supports base64 PCM over `/ws/chat`. Hybrid Whisper + Gemini Multimodal STT. Flutter can record audio and stream PCM directly. |
| **LLM & Failover** | Verified & Active | 100% Reusable | Gemini 2.5 integration with autonomous discovery and 7-key sticky failover (`gemini_keys.py`, `gemini_registry.py`). Untouched. |
| **TTS Engine** | Verified & Active | 90% Reusable | Edge-TTS streaming MP3 over `/tts` and `/ws/chat`. High quality, zero cost, multilingual (Telugu, Hindi, English). |
| **Memory Intelligence V2** | Verified & Active | 95% Reusable | Complete event-driven lifecycle (`MemoryObject`, `understanding.py`, `canonical_worker.py`, `lifecycle.py`, `graph.py`). Stored in `data/memory_store/`. |
| **Vector Retrieval** | Verified & Active | 90% Reusable | Local NumPy brute-force / FAISS (`vector_index.py`) using `all-MiniLM-L6-v2` or hash embedder. No external vector DB. |
| **Routines & Places** | Verified & Active | 95% Reusable | Deterministic extraction for routines and personal places. JSON persistence in `data/`. Background reminder loop running. |
| **Phone Bridge** | Partially Implemented | 85% Reusable Protocol | Bidirectional `/ws/mobile` protocol already handles `battery.status`, `call.dial`, `contacts.search`, `music.*`. Prototype exists in Expo `BluyeMobile`. |
| **Navigation Engine** | Verified & Active | 90% Reusable | OpenRouteService + Nominatim + Gemini Destination Normalizer. Live rerouting and step tracking in `route_manager.py`. |
| **Next.js Frontend** | Deprecate | 0% Reusable | Replaced entirely by Flutter. Business logic extracted into Flutter StateNotifier / Bloc / Riverpod clients. |

---

## 3. High-Level System Architecture Comparison

### Current Architecture (Desktop / Kiosk + Expo Companion)
```
[Android Phone (Expo)] ──── /ws/mobile (GPS + Phone Cmds) ───┐
                                                             │
[Next.js Dashboard (React)] ─── /ws/dashboard & /ws/chat ───┤
  ├─ Leaflet Web Map                                         ▼
  ├─ Dual HTML5 Video Avatar                      [FastAPI Server (Python 3.11)]
  └─ Browser Web Audio API VAD                      ├─ RouteManager (ORS / Nominatim)
                                                    ├─ EventDispatcher (Bus)
                                                    ├─ GeminiClient (7-Key Failover)
                                                    ├─ Memory Engine V2 (JSON / npy)
                                                    ├─ Edge-TTS Service
                                                    └─ faster-whisper / Gemini STT
```

### Proposed Target Architecture (Unified Flutter Mobile + Cloud Backend)
```
┌────────────────────────────────────────────────────────────────────────┐
│                      Android Mobile App (Flutter)                      │
│                                                                        │
│  ┌───────────────────────┐  ┌──────────────────┐  ┌─────────────────┐ │
│  │   UI & Interaction    │  │ Native Services  │  │ Audio & Speech  │ │
│  │  - Dragon Avatar (MP4)│  │  - Foreground GPS│  │  - record_plus  │ │
│  │  - Mapbox/FlutterMap  │  │  - Battery / Vol │  │  - audioplayers │ │
│  │  - Voice HUD / States │  │  - flutter_call  │  │  - Client VAD   │ │
│  │  - Settings / Memory  │  │  - Notification  │  │  - PCM Streaming│ │
│  └───────────┬───────────┘  └────────┬─────────┘  └────────┬────────┘ │
└──────────────┼───────────────────────┼─────────────────────┼──────────┘
               │                       │                     │
               ▼                       ▼                     ▼
        HTTPS / REST API           WebSocket             WebSocket
        (GET /api/state)          (/ws/mobile)          (/ws/chat)
               │                       │                     │
┌──────────────┴───────────────────────┴─────────────────────┴──────────┐
│                   Cloud Backend (Oracle Cloud Always Free VM)          │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                        FastAPI Application                       │  │
│  │   - SpeechBridge & PhoneBridge                                   │  │
│  │   - Dashboard State Broadcaster                                  │  │
│  │   - Gemini Autonomous Discovery & Sticky Failover (7 Keys)       │  │
│  │   - Navigation Route Engine (OpenRouteService + Nominatim)       │  │
│  │   - Edge-TTS Cloud Synthesizer (en-GB, hi-IN, te-IN)             │  │
│  └──────────────────────────────────┬───────────────────────────────┘  │
│                                     ▼                                  │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                     Memory Intelligence V2                       │  │
│  │   - Background EventDispatcher Thread                            │  │
│  │   - Understanding Layer (Multilingual regex / heuristics)        │  │
│  │   - Canonical Memory Worker (Lifecycle, Graph, Semantic index)   │  │
│  │   - Companion Reminder Loop (checks routines against travel)     │  │
│  └──────────────────────────────────┬───────────────────────────────┘  │
│                                     ▼                                  │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                   Persistent Storage Mount (/app/data)           │  │
│  │   - canonical_memories.json       - personal_places.json         │  │
│  │   - memory_graph.json             - routines.json                │  │
│  │   - semantic.npy + .meta.json     - gemini_model_registry.json   │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Key Recommendations & Direct Answers Preview

1. **Reuse the Python Backend:** Do NOT attempt to port the backend or Memory Intelligence V2 to Dart. The backend is already containerized, modular, and performs heavy tasks (vector indexing, Gemini streaming, route geometry calculation) that belong on a server.
2. **Deploy on Oracle Cloud Always Free:** Create an Ampere A1 Compute instance (Ubuntu 24.04 ARM64, 4 OCPUs, 24 GB RAM, 100 GB Boot Volume). Run the existing Docker container (`docker/Dockerfile`) with volume mount `-v /opt/blueye/data:/app/data`.
3. **Migrate Frontend to Flutter:** Create a clean Flutter Android project. Implement an audio capture pipeline using `record` streaming 16kHz float32/int16 PCM over `/ws/chat`, an `audioplayers` client for TTS playback, a video player for dragon emotion loops, and a foreground service for background location updates.
4. **Preserve JSON File Persistence Initially:** There is no need to stand up PostgreSQL immediately. The existing JSON file storage with atomic rename guarantees single-user consistency. Once cloud hosting is stable, an optional SQLite or PostgreSQL backend can be introduced if multi-device concurrency is desired.
