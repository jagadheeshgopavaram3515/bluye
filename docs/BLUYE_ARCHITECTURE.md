# Bluye Architecture Report

Bluye is built on the **proven Jarvis V2 engine** (producer/consumer threads
coordinated through a single Bus). The engine is reused unchanged except for the
Jarvis→Bluye rebrand; Bluye-specific motorcycle features are **additive layers**
(currently placeholders).

## Layered view

```
┌──────────────────────────── PRESENT (working today) ────────────────────────────┐
│  backend/assistant/  — the engine (rebranded Jarvis V2)                           │
│                                                                                   │
│   AudioInput → STT → Dispatcher → (commands→tools | LLM+realtime) → TTS           │
│        └──────────────── THE BUS (queues, events, turn IDs) ───────────────┘      │
│                                                                                   │
│   • core/      Bus(events) · pipeline · dispatcher · backchannel · emotion ·      │
│                humanizer · perf · log · config                                    │
│   • RESILIENCE core/resilience.py   HEALTH core/health.py (heartbeat+recovery)    │
│   • audio/  capture · vad · aec        stt/  recognizer · cloud                   │
│   • tts/    engine · service           memory/ engine·episodic·profile·           │
│   • llm/    gemini · realtime                  relationship·emotional·working·     │
│   • realtime/ manager·providers·…              vector_index·embeddings·extractor·  │
│   • tools/  registry·executor·router·          schema·store·migrate(14 files)     │
│             apps·files·browser         reminders/ scheduler                        │
└───────────────────────────────────────────────────────────────────────────────────┘
┌──────────────────────── FUTURE (placeholders, not wired) ────────────────────────┐
│  backend/api/      fastapi_app · websocket        frontend/  dragon dashboard      │
│  backend/bluye/    dragon_emotion · video_state · ble · telemetry · navigation ·   │
│                    android_bridge                                                  │
└───────────────────────────────────────────────────────────────────────────────────┘
```

## How the future layers attach (no engine rewrite)
- **Telemetry / navigation / music / calls** → register as new `ToolSpec`s in the
  existing `assistant.tools` registry; the LLM tool-calling path already routes to them.
- **Dragon avatar / dashboard** → a WebSocket surface (`api/websocket.py`) that
  consumes existing **Bus `gui_q`** events (status / subtitle / mood); `dragon_emotion`
  maps mood+telemetry → one of 7 avatar states.
- **Android bridge** → feeds helmet audio/text into the same Bus and plays replies back.
- **Reliability on the bike** → already provided by `core/health.py` (auto-recovery)
  and `core/resilience.py`; pairs with `restart: unless-stopped` in compose.

## Runtime layout
- **Code:** `backend/` (engine + placeholders). **State:** `data/` (`memory_store`,
  `cache`, `logs`) via `DATA_DIR` — Bluye has its **own brain**, separate from Jarvis.
- **Config:** env-driven (`backend/.env` from `.env.example`); `ASSISTANT_NAME=Bluye`.
- **Entrypoints:** `backend/run_bluye.bat` (local) · `docker compose` (container).

## Preserved guarantees
Streaming Gemini + fallbacks · realtime web grounding · multilingual STT/TTS
(incl. Tamil voice) · barge-in/interruption · long-term + vector + semantic memory ·
per-thread survivability + auto-recovery · the desktop tool layer.
