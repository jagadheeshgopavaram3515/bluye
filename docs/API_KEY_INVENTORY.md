# Bluye API Key Inventory

Audit date: 2026-07-31

This inventory is based on static tracing of the real codebase. I did not copy
or expose secret values. No root `.env` file was present in the visible
workspace during this audit, so "configured in this machine" can only be inferred
from committed code and the existing `backend/log .txt` boot log.

## Phase 1 - Inventory

| API key / service | Provider | Environment variable | Used? | Files using it | Purpose |
|---|---|---:|:---:|---|---|
| Gemini primary/fallback legacy key | Google AI | `GOOGLE_API_KEY` | Yes, fallback only | `backend/assistant/config.py`, `backend/assistant/llm/gemini_keys.py`, `backend/api/trace.py` | Used only if no numbered Gemini keys are configured; trace boot prints a masked prefix. |
| Gemini rotating keys | Google AI | `GEMINI_API_KEY_1` ... `GEMINI_API_KEY_7` | Yes, if set | `backend/assistant/config.py`, `backend/assistant/llm/gemini_keys.py` | Shared Gemini key pool for chat, audio STT, memory extraction, navigation resolver, tools, backchannel, realtime summarizer. |
| Realtime search / weather grounding | SerpAPI Google Search | `SERPAPI_KEY` | Yes | `backend/assistant/config.py`, `backend/assistant/realtime/providers.py`, `backend/assistant/llm/realtime.py` | Current web lookup, including weather/news/stock queries. Falls back to DuckDuckGo for the main realtime layer when allowed. |
| Holidays | Calendarific | `CALENDARIFIC_API_KEY` | Yes, narrow path | `backend/assistant/config.py`, `backend/assistant/llm/realtime.py`, `backend/assistant/commands/handlers.py` | Trip holiday planning command. |
| Navigation routes / map snap | OpenRouteService | `OPENROUTESERVICE_API_KEY` | Yes | `backend/navigation/route_engine.py`, `backend/navigation/map_matcher.py` | Driving route geometry/steps, optional raw GPS road snapping. |
| Geocoding / place search | Nominatim / OpenStreetMap | none | Yes, no key | `backend/navigation/geocoder.py`, `backend/navigation/place_search.py` | Destination text -> coordinates and candidate search. |
| Weather | SerpAPI or DuckDuckGo via realtime layer | `SERPAPI_KEY` optional | Yes | `backend/assistant/realtime/manager.py`, `backend/assistant/realtime/providers.py`, `backend/assistant/llm/gemini.py` | Weather questions trigger current web context; not a dedicated weather API. |
| Maps frontend rendering | Leaflet/OpenStreetMap tiles/client map | none found | Yes, no key | `dashboard/components/navigation/LiveMap.tsx`, `dashboard/services/bluyeApi.ts` | Renders route returned by backend. No Google Maps key found. |
| TTS | Microsoft Edge TTS, optional local Piper | none | Yes, no key | `backend/api/fastapi_app.py`, `backend/assistant/tts/engine.py`, `dashboard/components/VoiceController.tsx` | Text to MP3/audio playback. `TTS_BACKEND=edge` by default; Piper uses local model path, not API key. |
| STT local | faster-whisper | none | Yes, no key | `backend/assistant/stt/recognizer.py` | Local speech recognition. |
| STT cloud / hybrid | Google Gemini audio | Gemini key pool | Yes in `/ws/chat` and `/stt`; optional in core voice pipeline | `backend/api/runtime.py`, `backend/api/websocket.py`, `backend/api/fastapi_app.py`, `backend/assistant/stt/cloud.py`, `backend/assistant/stt/recognizer.py` | Multilingual audio transcription through Gemini. Core thread uses it only when `HYBRID_STT=true`; API websocket uses Gemini audio STT directly. |
| IP geolocation | ipinfo.io | none | Yes, narrow path | `backend/assistant/llm/realtime.py`, `backend/assistant/commands/handlers.py` | Fallback country detection for trip holiday planning. |

## Gemini Keys And Models

The code supports exactly seven numbered Gemini keys:

```text
GEMINI_API_KEY_1
GEMINI_API_KEY_2
GEMINI_API_KEY_3
GEMINI_API_KEY_4
GEMINI_API_KEY_5
GEMINI_API_KEY_6
GEMINI_API_KEY_7
```

Real usage:

```text
config.py loads GEMINI_API_KEY_1..7
    -> gemini_keys.GeminiKeyManager filters non-empty keys
    -> GeminiApiClient / GeminiModelsProxy
    -> every GEMINI_API_CLIENT consumer
```

So the seven Gemini keys are not dead config. If values are present in `.env`,
they are used in real code through the shared manager. On rate limit (`429` /
`RESOURCE_EXHAUSTED`), the manager cools that key down and rotates to the next
available key.

If none of the seven numbered keys are set, the code falls back to
`GOOGLE_API_KEY` as a single Gemini key.

Configured model defaults in code:

| Use | Env var | Default model |
|---|---|---|
| Main chat generation | `GEMINI_MODEL` | `gemini-2.5-flash` |
| Main chat fallback models | `GEMINI_FALLBACK_MODELS` | `gemini-2.5-flash-lite`, `gemini-flash-lite-latest` |
| Hybrid/cloud STT | `HYBRID_STT_MODEL` | `gemini-2.5-flash-lite` |
| Memory extraction | `MEMORY_EXTRACTION_MODEL` | `gemini-2.5-flash-lite` |
| Backchannel listening sounds | `BACKCHANNEL_MODEL` | `gemini-2.5-flash-lite` |
| Realtime summarizer | `REALTIME_SUMMARIZER_MODEL` | `gemini-2.5-flash-lite` |
| Tool selection | `TOOLS_SELECTION_MODEL` | `gemini-2.5-flash-lite` |
| Tool response phrasing | `TOOLS_RESPONSE_MODEL` | `gemini-2.5-flash-lite` |
| Destination resolver | `DEST_RESOLVER_MODEL` | `gemini-2.5-flash-lite` |

Runtime evidence in `backend/log .txt` shows an older/current run had:

```text
GEMINI_MODEL=gemini-flash-lite-latest
HYBRID_STT_MODEL=gemini-flash-lite-latest
TTS_BACKEND=edge
STT_MODEL_SIZE=base
```

That means your actual runtime environment had overridden at least those model
defaults during that logged run.

## Phase 2-3 - Complete Code Paths

### Gemini chat generation

```text
Dashboard mic or typed input
    -> dashboard/components/VoiceController.tsx
    -> WS /ws/chat
    -> backend/api/websocket.py ws_chat()
    -> runtime.get_gemini_client()
    -> assistant/llm/gemini.py GeminiClient.stream()
    -> RealTimeManager maybe fetches current context
    -> GEMINI_API_CLIENT.models.generate_content_stream()
    -> Google Gemini streamGenerateContent
    -> sentence chunks over WebSocket
    -> dashboard calls POST /tts
    -> frontend plays audio and renders avatar state
```

REST chat path:

```text
POST /chat
    -> backend/api/fastapi_app.py chat()
    -> runtime.get_gemini_client()
    -> GeminiClient.stream()
    -> Gemini streamGenerateContent
    -> JSON ChatResponse
```

Core voice-thread path:

```text
Mic capture
    -> STTService
    -> Dispatcher
    -> command handler first
    -> GeminiClient.stream() if not a command/tool
    -> bus.speak()
    -> TTSService
```

### Gemini cloud STT

Web/API path:

```text
User speaks in dashboard
    -> VoiceController VAD sends audio_pcm16 to /ws/chat
    -> backend/api/websocket.py
    -> runtime.get_audio_stt()
    -> assistant/stt/cloud.py GeminiAudioSTT.transcribe()
    -> GEMINI_API_CLIENT.models.generate_content()
    -> Gemini generateContent with audio/wav part
    -> transcript
    -> navigation/phone/beast command detection
    -> Gemini chat if not deterministic command
```

`POST /stt` test helper:

```text
Upload audio
    -> backend/api/fastapi_app.py /stt
    -> miniaudio decode
    -> runtime.get_audio_stt()
    -> GeminiAudioSTT.transcribe()
    -> JSON transcript
```

Core assistant path:

```text
Mic capture
    -> assistant/stt/recognizer.py STTService
    -> if HYBRID_STT=true, GeminiAudioSTT first
    -> if cloud empty/error/timeout, local faster-whisper fallback
```

### Realtime weather/news/search

```text
User asks "weather/latest/news/stock/forecast..."
    -> /ws/chat or /chat
    -> GeminiClient.stream()
    -> RealTimeManager.needs_realtime()
    -> cache.get_cached(query, kind)
    -> SerpAPIProvider if SERPAPI_KEY exists, else DuckDuckGoProvider
    -> optional article extraction
    -> optional Gemini realtime summarizer if REALTIME_SUMMARIZE=true
    -> cache.put_cached()
    -> realtime context injected into main Gemini prompt
    -> Gemini answer
    -> frontend TTS/rendering
```

Weather is not a separate `/weather` endpoint and does not use OpenWeather.
It is classified as `kind=weather` in the realtime manager and cached for
`REALTIME_TTL_WEATHER_S` seconds.

### Navigation / maps / routes

Voice route:

```text
User says "navigate to Charminar"
    -> dashboard VoiceController
    -> WS /ws/chat
    -> backend/api/websocket.py bridge.detect_navigation_intent()
    -> asyncio task _supervised_route_start()
    -> route_manager.start()
    -> mobile_gps.snapshot()
    -> map_matcher.match() optional ORS Snap if MAP_MATCH_ENABLED=true
    -> place_search.search_destination()
    -> personal places shortcut, or Gemini destination resolver, or Nominatim
    -> route_engine.route()
    -> OpenRouteService directions
    -> JSON parse into Route/polyline/steps
    -> navigation_state.set_route()
    -> dashboard/services/bluyeApi.ts polls GET /api/navigation/route
    -> Leaflet map renders route
```

Manual route debug path:

```text
POST /api/navigation/test
    -> route_manager.start_profiled()
    -> same route pipeline
```

Clarification path:

```text
Frontend chooses clarification option
    -> POST /api/navigation/clarification
    -> route_manager.start_geocoded()
    -> OpenRouteService route
    -> dashboard route poll updates
```

### TTS

```text
Gemini or deterministic reply arrives in dashboard
    -> dashboard/components/VoiceController.tsx speak()
    -> POST /tts with { text, turn_id }
    -> backend/api/fastapi_app.py _tts_response()
    -> edge_tts.Communicate(...)
    -> MP3 bytes
    -> browser Audio plays
    -> frontend sends audio_start/audio_end to /ws/chat
    -> dashboard avatar state updates
```

Core local TTS path:

```text
Dispatcher or reminder calls bus.speak()
    -> TTSService
    -> make_tts_engine()
    -> EdgeStreamingTTS or PiperTTS
    -> in-memory audio playback
```

## Phase 4 - Used / Unused Findings

Used:

| Env var | Status |
|---|---|
| `GEMINI_API_KEY_1` ... `GEMINI_API_KEY_7` | Used if configured; all non-empty slots enter the rotation pool. |
| `GOOGLE_API_KEY` | Used only as fallback when numbered Gemini keys are all absent. |
| `SERPAPI_KEY` | Used by the main realtime provider and old `assistant.llm.realtime` helper. |
| `CALENDARIFIC_API_KEY` | Used by `plan a trip` / holiday command path. |
| `OPENROUTESERVICE_API_KEY` | Used by route directions and optional map matching. |

No dedicated key found / not used:

| Expected key | Finding |
|---|---|
| Weather API key | No dedicated weather key. Weather goes through realtime search. |
| Google Maps key | No frontend Google Maps API key found. Routes use ORS; maps render from returned route data. |
| TTS API key | No TTS key. Edge TTS is library/network based; Piper is local. |
| STT API key | Local STT has no key; cloud STT uses Gemini key pool. |

Possibly stale code:

`backend/assistant/llm/realtime.py` is still imported by
`backend/assistant/commands/handlers.py` for trip holidays. Its SerpAPI
`real_time_search()` helper was not found as an active call path, because current
chat realtime grounding uses `backend/assistant/realtime/*` instead.

## Phase 5 - Request Details

### Gemini generateContent / streamGenerateContent

| Field | Value |
|---|---|
| Base URL | Hidden by `google.genai` SDK |
| Method | SDK call, HTTPS POST underneath |
| Auth | API key passed to `genai.Client(api_key=...)` |
| Endpoints in traces | `generateContent`, `streamGenerateContent` |
| Request body | prompt text, optional audio/wav part, optional generation config |
| Response | `resp.text` or stream chunks with `.text` |
| Timeout | Main `/ws/chat` wraps chat generation in `asyncio.wait_for(..., timeout=30)`; cloud STT has `HYBRID_STT_TIMEOUT_S`; tools/backchannel have their own thread timeouts |
| Retry / rotation | Key rotation on 429; main chat also tries fallback models |
| Cache | Destination resolver has in-memory cache; realtime context has disk cache; normal chat is not response-cached |
| Failure handling | Gemini chat returns fallback text; cloud STT falls back to Whisper/empty; tools/backchannel skip/fallback |

### SerpAPI Google Search

| Field | Value |
|---|---|
| Base URL | Hidden by `serpapi.GoogleSearch` |
| Method | SDK request |
| Auth | Query param `api_key=config.SERPAPI_KEY` |
| Query params | `engine=google`, `hl`, `gl`, `q`, `num`, `api_key` |
| Response JSON | `answer_box`, `knowledge_graph`, `organic_results` |
| Timeout | Not explicit in SerpAPI SDK path |
| Retry | None in code |
| Cache | Realtime manager disk cache by query hash and kind |
| Failure handling | Logs warning and returns empty context; Gemini answers without realtime data |

### DuckDuckGo fallback

| Field | Value |
|---|---|
| Base URL | `https://html.duckduckgo.com/html/` if library path fails |
| Method | GET |
| Auth | none |
| Query params | `q` |
| Headers | `User-Agent: Mozilla/5.0 (compatible; BluyeBot/1.0)` |
| Timeout | `REALTIME_FETCH_TIMEOUT_S` for HTML fallback |
| Cache | Same realtime disk cache after context build |
| Failure handling | Returns empty result list |

### Calendarific

| Field | Value |
|---|---|
| Base URL | `https://calendarific.com/api/v2/holidays` |
| Method | GET |
| Auth | query param `api_key` |
| Query params | `api_key`, `country`, `year`, optional `month` |
| Timeout | 8 seconds |
| Cache | none |
| Failure handling | Spoken fallback: could not fetch / not configured |

### OpenRouteService Directions

| Field | Value |
|---|---|
| Base URL | `https://api.openrouteservice.org/v2/directions/driving-car/geojson` |
| Method | POST |
| Auth | `Authorization` header containing `OPENROUTESERVICE_API_KEY` |
| Headers | `Authorization`, `Content-Type: application/json` |
| Body | `coordinates: [[start_lon,start_lat],[dest_lon,dest_lat]]`, `instructions: true` |
| Timeout | 15 seconds |
| Response JSON | GeoJSON `features[0].geometry.coordinates`, `properties.summary`, `segments[].steps[]`, `bbox` |
| Cache | Active route stored in memory; no external response cache |
| Failure handling | Missing key/network/HTTP/JSON/empty route returns `None`, logs `ROUTE_FAILED` |

### OpenRouteService Snap

| Field | Value |
|---|---|
| Base URL | `https://api.openrouteservice.org/v2/snap/driving-car/json` |
| Method | POST |
| Auth | `Authorization` header with same ORS key |
| Body | `locations: [[lon,lat]]`, `radius` |
| Timeout | `MAP_MATCH_TIMEOUT_S` |
| Cache | none |
| Failure handling | Any failure uses raw GPS |

### Nominatim

| Field | Value |
|---|---|
| Base URL | `https://nominatim.openstreetmap.org/search` |
| Method | GET |
| Auth | none |
| Query params | `q`, `format=jsonv2`, `limit`, `addressdetails` |
| Headers | `User-Agent: Bluye-Navigation/1.0 (...)`, `Accept-Language: en` |
| Timeout | 10 seconds |
| Response JSON | list with `lat`, `lon`, `display_name` |
| Cache | Place search has candidate/history logic; destination Gemini resolver caches text normalization |
| Failure handling | Returns `None`, route start fails gracefully |

### Edge TTS

| Field | Value |
|---|---|
| Base URL | Hidden by `edge_tts` library |
| Method | library streaming call |
| Auth | none in code |
| Request | text, voice, optional rate/pitch |
| Response | streamed audio chunks, MP3 bytes |
| Timeout | no explicit timeout in `/tts`; service catches exceptions |
| Cache | none |
| Failure handling | `/tts` returns 503; local TTS skips failed line and keeps service alive |

## Phase 6 - Architecture

Weather:

```text
User
    -> Bluye voice/chat
    -> GeminiClient realtime classifier
    -> Realtime cache
    -> SerpAPI or DuckDuckGo
    -> snippets/extracts
    -> Gemini answer
    -> TTS
    -> Frontend
```

Navigation:

```text
User
    -> Bluye VoiceController
    -> /ws/chat
    -> Navigation intent detection
    -> Phone GPS snapshot
    -> Optional ORS Snap
    -> Personal places / Gemini resolver / Nominatim
    -> ORS Directions
    -> Navigation state
    -> /api/navigation/route
    -> Dashboard map
```

Gemini chat:

```text
User
    -> STT or typed message
    -> deterministic command/tool gates
    -> Gemini key manager
    -> Gemini model
    -> memory write / background intelligence
    -> TTS
    -> frontend rendering
```

TTS:

```text
Reply text
    -> /tts or TTSService
    -> voice detection
    -> Edge TTS or Piper local
    -> audio bytes/playback
    -> frontend audio events
    -> dashboard state
```

STT:

```text
Mic audio
    -> VAD
    -> Gemini audio STT in dashboard/API path
    -> local faster-whisper fallback/core path
    -> transcript
    -> dispatcher / websocket handler
```

## Phase 7 - Performance

| API | Cached? | Duration | Duplicate protection | Rate limits / cost | Offline fallback |
|---|---:|---|---|---|---|
| Gemini chat | No | n/a | repeated transcripts dropped; dispatch interval throttle | Paid/quota-limited; key rotation + fallback models | fallback canned response only |
| Gemini audio STT | No | n/a | VAD/noise/self-echo filters | Costs one Gemini call per transcribed audio turn on API path; core hybrid off by default | local faster-whisper fallback in core; empty transcript in websocket/API failure |
| Gemini destination resolver | Yes | in-memory, bounded 512 confident entries | cache key text + city | Small model call per uncached destination | raw aliases + Nominatim |
| Gemini memory extraction | No response cache | background cadence | importance gate | Background small-model calls | heuristic extractor |
| Gemini backchannel | No | rate-limited by gaps/counts | per-turn cap and timeout | Tiny extra calls while user speaks | skipped |
| Realtime search/weather | Yes | weather 15 min, news 30 min, general 12 h | query hash cache | SerpAPI quota if key exists; DDG fallback no key | empty context, normal Gemini |
| Calendarific | No | n/a | command only | API quota/cost depends Calendarific plan | spoken failure |
| ORS directions | Active route only | until cleared/replaced | latest request wins | ORS plan quota | no active route |
| ORS snap | No | n/a | only if `MAP_MATCH_ENABLED=true` | extra ORS call before route | raw GPS |
| Nominatim | No direct response cache | n/a | place ranking and aliases | usage-policy rate sensitivity | route fails gracefully |
| Edge TTS | No | n/a | frontend turn IDs prevent stale playback | network dependency, no key | Piper optional/local for English; failed line skipped/503 |

## Phase 8 - Security Review

| Check | Result |
|---|---|
| Secrets in `.env` only | Code loads from env; no real secret values found in source. |
| Hardcoded keys | No full keys found. |
| Exposed to frontend | ORS/Gemini/SerpAPI/Calendarific keys remain backend-only. Frontend only sees backend URLs. |
| Rotatable | Gemini numbered keys are rotatable; ORS/SerpAPI/Calendarific are normal env rotation. |
| Logged accidentally | `backend/api/trace.py` logs the first 8 chars of `GOOGLE_API_KEY`; `backend/log .txt` contains masked prefixes. This is better than full keys, but still avoid committing runtime logs. |
| Error handling | Generally good: most external calls catch exceptions and degrade. |
| Retry logic | Strongest for Gemini key rotation/fallback; weak/none for ORS, Calendarific, SerpAPI. |
| Frontend leakage | No key-bearing request from dashboard/mobile found. |

## Direct Answers

Where is the weather API key used?

There is no dedicated weather API key. Weather queries use `SERPAPI_KEY` through
`assistant/realtime/providers.py`, or DuckDuckGo if SerpAPI is unavailable.

What endpoint uses the Maps API?

No Google Maps API key is used. The active backend endpoint is
`GET /api/navigation/route`, which returns ORS route data to the dashboard map.
Manual/debug route creation uses `POST /api/navigation/test`.

How does Gemini get called?

All Gemini callers go through `GEMINI_API_CLIENT`, backed by
`GeminiKeyManager`. The main chat uses `generate_content_stream`; STT/resolver/
memory/tools/backchannel/summarizer use `generate_content`.

What happens if the weather API fails?

Realtime context returns empty. Gemini answers without current web grounding.
For weather this may be stale or generic; there is no dedicated weather fallback.

Which APIs are cached?

Realtime web/weather/news context is disk-cached. Gemini destination resolution
is in-memory cached. Active navigation route is stored in memory. Normal Gemini
chat, TTS, ORS route calls, Calendarific, and STT are not response-cached.

Which API is called first when I ask "What's the weather today?"

The first external API is SerpAPI Google Search if `SERPAPI_KEY` exists and
`REALTIME_PROVIDER` is `auto`/`serpapi`; otherwise DuckDuckGo. After that, the
main Gemini chat call is made with the weather context injected.

Which API keys are unused and can be removed?

From code tracing, none of the loaded key variables are completely unused:
`GEMINI_API_KEY_1..7`, `GOOGLE_API_KEY` fallback, `SERPAPI_KEY`,
`CALENDARIFIC_API_KEY`, and `OPENROUTESERVICE_API_KEY` all have call paths.
But `GOOGLE_API_KEY` can be removed if you definitely configure at least one
`GEMINI_API_KEY_1..7`. `CALENDARIFIC_API_KEY` can be removed only if you do not
want the "plan a trip" holiday lookup feature.
