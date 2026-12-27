# FastAPI dependency audit
VERIFIED backend/api/fastapi_app.py:create_app registers routes below. Flutter replacements are PROPOSED. No authentication dependency is present in inspected create_app routes; wildcard CORS is not authentication. API runtime clients and dashboard/phone state are process singletons, not a multi-user database/session system.

| Endpoint | Method | Purpose | Flutter replacement | Local Python feasibility |
|---|---|---|---|---|
| / | GET | webtest HTML | diagnostic screen | Unneeded local web page |
| /health | GET | runtime health/mode | state stream | Pure function |
| /chat | POST | message -> reply/emotion/language/mode; beast shortcut | ConversationService | Gemini dependency closure |
| /tts | GET/POST | text(+turn_id POST) -> audio/mpeg | SpeechService | Edge runtime proof needed |
| /stt | POST multipart | uploaded file -> transcript/language | STT adapter | decoder/NumPy/SDK proof needed |
| /api/dashboard/state | GET | state snapshot | state repository | Pure snapshot |
| /api/mobile/location | GET | GPS snapshot | Kotlin location stream | Native replacement |
| /api/mobile/gps-status | GET | connection/fix diagnostics | native status stream | Transport concept changes |
| /api/navigation/route | GET/DELETE | route/clarification, stop | NavigationService | Network routing still needed |
| /api/navigation/clarification | GET/POST | options and index choice | selection service | Pure logic + routing |
| /api/navigation/places | GET | saved slots | places repository | Local persistence |
| /api/navigation/places/{slot} | PUT/DELETE | name/lat/lon CRUD | repository | Local persistence |
| /api/navigation/test | POST | destination debug route | debug command | Keep developer-only |
| /ws/chat | WS | audio/text turns, sentence/done/command, playback lifecycle | typed turn event bus | Port coordinator |
| /ws/dashboard | WS | snapshots/broadcast updates | Dart stream | No socket needed |
| /ws/mobile | WS | GPS, command/results, phone events | Kotlin channels | Local bridge replaces network |

Schemas: ChatRequest.message; ChatResponse.reply/emotion/language/mode; TTSRequest.text/turn_id; clarification index; PersonalPlaceRequest name/latitude/longitude; NavigationTestRequest destination. WS done additionally carries interpretation/emotional_decision and avatar_emotion; REST chat follows legacy stream and does not expose the same structured contract.

Startup owns dashboard watchdog, route monitoring, event worker registration and reminder loop. Shutdown trace summary is not proof every queue is durably drained. Replacing routes without these startup responsibilities loses features.

Dependency graph: API -> bridge/runtime -> Gemini proxy/registry + memory + realtime; WS -> local understanding -> phone/navigation shortcuts -> structured Gemini -> EmotionalController -> events; navigation -> GPS + Nominatim/location context + ORS routing/snap; reminders -> routines + speech bridge. Desktop core dispatcher -> commands + tool router is another entry point; /ws/chat does not automatically expose every desktop registered tool.

Requirements files include google-genai, NumPy, faster-whisper/CTranslate2 dependency, sounddevice/PortAudio, webrtcvad, miniaudio, webrtc-audio-processing, edge-tts, pygame, requests, SerpAPI client, duckduckgo-search, trafilatura/readability/bs4/lxml, dotenv, psutil, FastAPI/Uvicorn/multipart and Playwright; desktop adds sentence-transformers/torch. Docker apt supplies system libraries. None is an Android compatibility certificate.

Local Python functions can be invoked through a Kotlin runtime bridge if imports resolve; an HTTP endpoint cannot be called in-process merely by keeping its decorator. A loopback FastAPI server is feasible in principle but adds lifecycle, port/auth and packaging work. Prefer transport-independent service contracts; leave server optional. Native dependency compatibility UNKNOWN until isolated APK build.

