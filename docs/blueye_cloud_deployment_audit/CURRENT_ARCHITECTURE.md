# Current Architecture Audit

**Entrypoint:** `backend/api_server.py` (`uvicorn.run("api.fastapi_app:app", host="0.0.0.0", port=8085)`)  
**Docker Entrypoint:** `docker/Dockerfile` (`BLUYE_API_PORT=8080`, `MEMORY_EMBED_BACKEND=hash`, `DEMO_MODE=true`)

## 1. Implemented vs. Planned Features
- **Implemented & Active:** FastAPI REST + `/ws/chat`, `/ws/dashboard`, `/ws/mobile`, Gemini 7-key failover (`gemini_keys.py`), autonomous model registry (`gemini_registry.py`), Edge-TTS (`edge-tts>=7.4.2`), `GeminiAudioSTT` + `faster-whisper`, Memory Intelligence V2 (`understanding.py`, `canonical_worker.py`, `lifecycle.py`, `graph.py`, `vector_index.py`), OpenRouteService + Nominatim navigation, Companion Reminder loop (`companion.py`).
- **Partially Implemented:** Android phone bridge (`phone_bridge.py`) — battery/contacts/dialer work; in-call answer/reject and media transport need native Android modules.
- **Not Implemented (Zero Code):** PostgreSQL, SQLAlchemy, pgvector, LangGraph, LangChain, `google-cloud-speech`.

## 2. External Integrations
- **Required for Voice:** Gemini API (`google-genai`), Edge-TTS (`edge-tts`, free Microsoft endpoint).
- **Optional:** OpenRouteService (`OPENROUTESERVICE_API_KEY`, 2,000 req/day free), Nominatim (free, 1 req/s), SerpAPI (`SERPAPI_KEY`, 100/mo free) with DuckDuckGo fallback (free), Calendarific (`CALENDARIFIC_API_KEY`, optional).
