# Bluye Migration Report

**Source:** `D:\GenAi_Project\Dhasha avatar project v1\jarvis` (Jarvis V2)
**Target:** `D:\Bluye`
**Method:** selective copy of the approved KEEP set → rebrand → scaffold. Jarvis was **not modified, not moved**. Only copies were written into `D:\Bluye`.

## Result
- **96** files in `D:\Bluye` (63 engine + tests + docs + model + scaffolds + reports).
- **40/40 tests pass** (resilience 13, tools 22, story-pipeline 5).
- No secrets, no Jarvis memory/state, no legacy files copied.

## Files COPIED from Jarvis (verbatim, then rebranded)
| Group | Items |
|---|---|
| Engine | `assistant/` — **63 files** (core, audio, stt, tts, memory ×14, llm, realtime, tools, commands, reminders, gui, config) → `backend/assistant/` |
| Entry/deps | `main.py`, `requirements-assistant.txt`, `.env.example` → `backend/` |
| Tests | `test_resilience.py`, `test_tools.py`, `test_story_pipeline.py`, `__init__.py` → `tests/` |
| Docs | `ARCHITECTURE.md`, `RELIABILITY.md`, `tools/README.md` → `docs/` |
| Model | `models/en_GB-alan-medium.onnx` (+`.json`, 63 MB Piper voice) → `backend/models/` |

## Files CREATED (new for Bluye)
| Path | Purpose |
|---|---|
| `backend/api/{__init__,fastapi_app,websocket}.py` | FastAPI + WebSocket **placeholders** |
| `backend/bluye/{__init__,dragon_emotion,video_state,ble,telemetry,navigation,android_bridge}.py` | Bluye subsystem **placeholders** |
| `frontend/{README.md,index.html}` | dragon-avatar dashboard placeholder |
| `docker/Dockerfile`, `docker/docker-compose.yml`, `.dockerignore` | container build |
| `backend/run_bluye.bat` | local launcher (sets `DATA_DIR=../data`) |
| `data/{memory_store,cache,logs}/.gitkeep` | empty runtime dirs |
| `docs/*` (this + 4 reports) | deliverables |

## Files MODIFIED (rebrand Jarvis→Bluye, no functional change)
- **43 files** rebranded (`Jarvis`/`JARVIS`/`jarvis` → `Bluye`/`bluye`). Key functional touch-points:
  - `config.py`: `ASSISTANT_NAME` default → **Bluye** (cascades to wake word, `INTERRUPT_WORDS`, greeting).
  - `llm/gemini.py`: persona `SYSTEM_PROMPT` name tokens.
  - `core/dispatcher.py`: early-command wake word → `bluye`.
  - `core/log.py`: log file → `bluye.log`.
  - `gui/app.py` + `main.py`: `JarvisGUI` → `BluyeGUI` (consistent in def + import).
- **3 test files**: `sys.path` adjusted to point at `backend/` (harness only, no logic change).
- `.env.example`: rebranded + appended a Bluye runtime block (`DATA_DIR`, `ASSISTANT_NAME`, Piper hints).

## Files SKIPPED (per approved audit)
`.env` (real secrets) · `memory_store/*` + `vector_memory.json` + `memory.json` + `conversation_history.json` + `mood_state.json` + `user_name.txt` + `performance_log.json` (Jarvis's brain/state) · `cache/*` · `*.log` · legacy: `jarvice.py`, `jar.py/jar2.py/jar3.py`, `gui_module.py` · notebooks: `jarvis.ipynb` · scratch: `diagnose_microphone.py`, `voicetest.py`, `smoke_test.py`, `test.py`, `test_demo_mode.py`, `run_demo.py`, `test.txt` · `.vscode/`.

## Preserved capabilities (verified importable + tested)
Voice pipeline · Memory engine · Semantic memory · Episodic memory · Vector DB · Realtime layer · Tool layer (13 tools) · Health monitor · Recovery system · Reminder system.
