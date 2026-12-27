# Bluye Android Migration — Environment, FastAPI Comparison & Status Audit

**Date:** 2026-12-27  
**Project Root:** `d:\Bluye\bluye_android` (`com.bluye.bluye_android`)

---

## Part C — Original FastAPI Backend vs Android App Comparison

### How the Original Web App Communicates with FastAPI
- `dashboard/services/bluyeApi.ts` + `dashboard/app/page.tsx` connect to FastAPI (`http://localhost:8085` via `NEXT_PUBLIC_BLUYE_API` in `dashboard/.env.local`):
  - `WS /ws/dashboard`: pushes avatar state, emotion, mode, telemetry, and captions.
  - `WS /ws/chat`: streams microphone PCM16 audio chunks -> Whisper/Gemini STT -> Understanding Engine -> Gemini 7-key LLM -> EmotionalController -> `done` payload.
  - `POST /tts`: synthesizes Edge-TTS MP3 audio (`en-GB-RyanNeural` / `en-GB-ThomasNeural`, `hi-IN-MadhurNeural`, `te-IN-MohanNeural`).
  - `GET /api/navigation/route` & `POST /api/navigation/clear`: polls ORS route state & clarification candidates.

### What Has Been Migrated into Dart/Kotlin vs What Remains FastAPI-Only

| Capability | Original FastAPI Module | Current Android Dart/Kotlin Implementation | Status |
|---|---|---|---|
| **Horizontal 1280×720 Dragon Cockpit** | `dashboard/app/page.tsx`, `BluyeAvatar.tsx`, `Speedometer.tsx`, `VoiceBanner.tsx`, `StatusBar.tsx` | `bluye_cockpit_screen.dart`, `bluye_avatar.dart`, `bluye_dashboard_widgets.dart` (full-bleed 20:9 + Rajdhani + 17 MP4 clips + 3 MP3s) | Migrated to Flutter |
| **GPS / Location Bridge** | `BluyeMobile/services/locationService.js` -> HTTP POST | `LocationBridge.kt` (`LocationManager`) + `location_bridge.dart` | Migrated to Kotlin + Dart |
| **Nav Intent & Q&A Parser** | `backend/api/bridge.py` (`detect_navigation_intent`, `detect_beast_command`) | `navigation_intent_parser.dart` + `bluye_assistant_controller.dart` (`Navigate to...`, `Take me to...`, `Where should I turn?`, `Repeat...`, `How far?`, `Stop/Cancel navigation`) | Migrated to Dart |
| **Geocoding, Place Search & Clarification** | `geocoder.py`, `place_search.py`, `clarification_agent.py` | `nominatim_geocoder.dart` (aliases, expanding 5/10/25km viewbox, ranking, proximity guard, top-3 clarification) | Migrated to Dart |
| **ORS Directions & Snap** | `route_engine.py`, `map_matcher.py`, `navigation_state.py`, `route_manager.py` | `ors_client.dart`, `navigation_math.dart`, `navigation_service.dart`, `bluye_map_view.dart` | Migrated to Dart |
| **Personal Places** | `personal_places.py` (JSON) | `personal_places_store.dart` (SQLite `bluye_navigation.db`) | Migrated to Dart + SQLite |
| **Microphone Capture + VAD** | `VoiceController.tsx` WebAudio (`VAD_START=0.035`, `VAD_STOP=0.018`) | `AudioCaptureBridge.kt` (`AudioRecord` 16kHz mono PCM16 + RMS VAD -> WAV) + `audio_capture_bridge.dart` | Migrated to Kotlin + Dart |
| **Gemini STT (Multimodal Audio)** | `backend/assistant/stt/cloud.py` (`GeminiAudioSTT`) | `gemini_client.dart::transcribeAudio()` (requires user-provisioned Gemini key in Keystore) | Migrated to Dart |
| **Gemini 7-Key Sticky Failover + Personality** | `gemini.py`, `gemini_keys.py`, `gemini_registry.py` | `gemini_client.dart` (`models.list()` discovery, `gemini-flash-lite-latest`, 7-slot sticky failover, `SYSTEM_PROMPT`) | Migrated to Dart |
| **Edge-TTS Multilingual Voices** | `backend/assistant/tts/engine.py` | `edge_tts_client.dart` (direct Edge-TTS WebSocket `Sec-MS-GEC` + `en-GB-RyanNeural` / `hi-IN-MadhurNeural` / `te-IN-MohanNeural` + optional FastAPI `/tts` fallback) | Migrated to Dart |
| **Conversation History & Memory** | `backend/assistant/memory/*` (PostgreSQL + FAISS + SentenceTransformer + background consolidation) | `memory_store.dart` (SQLite `bluye_memory.db` turn history + fact table; semantic embeddings/consolidation workers not yet ported) | Partial (SQLite history active; FAISS/Memory V2 workers pending) |
| **Real-Time Web Search / News / Weather** | `backend/assistant/realtime/*` (SerpAPI, Calendarific, DuckDuckGo) | Not yet migrated to Dart | Still FastAPI-only |
| **Phone Controls & Accessibility Tools** | `BluyeMobile/` + `backend/assistant/tools/*` | `RECORD_AUDIO` + `LocationManager` + `AndroidKeyStore` active; Accessibility/Call/Media actions pending | Pending Milestone |
| **Local Offline Whisper Fallback** | `faster-whisper` in Python | Not bundled on Android; relies on Gemini Multimodal STT | FastAPI-only |

---

## Part D — Environment & Credential Migration Matrix

> No secret values are ever bundled in Flutter assets, Dart source, Gradle files, or the APK. Runtime secrets are encrypted via `AndroidKeyStore` (`AES/GCM/NoPadding`) in `CredentialStore.kt`.

| Variable Name | Purpose | Existing Consumer | Android Consumer | Classification | Migration Status |
|---|---|---|---|---|---|
| `GEMINI_API_KEY_1` .. `GEMINI_API_KEY_7` | 7-slot Gemini API credentials for sticky failover | `gemini_keys.py`, `config.py` | `CredentialStore.kt` (`gemini_api_key_1..7`) -> `gemini_client.dart` | **Secret** | Migrated (post-install Keystore provisioning in Settings) |
| `OPENROUTESERVICE_API_KEY` | ORS Directions & Snap-to-Road API key | `route_engine.py`, `map_matcher.py` | `CredentialStore.kt` (`openrouteservice_api_key`) -> `ors_client.dart` | **Secret** | Migrated (post-install Keystore provisioning in Settings) |
| `SERPAPI_KEY` | Real-time search / reviews / weather API | `assistant/realtime/` | None yet | **Secret** | Not yet migrated |
| `CALENDARIFIC_API_KEY` | Holiday lookup API | `assistant/realtime/` | None yet | **Secret** | Not yet migrated |
| `GOOGLE_API_KEY` | Legacy single Gemini fallback key | `config.py`, `stt/cloud.py` | Replaced by `GEMINI_API_KEY_1..7` | **Secret** | Superseded by 7-slot Keystore |
| `GEMINI_PRIMARY_MODEL` / `GEMINI_MODEL` | Preferred primary model (`gemini-flash-lite-latest`) | `config.py`, `gemini_registry.py` | `gemini_client.dart::primaryModelPolicy` | Non-secret | Migrated |
| `GEMINI_FALLBACK_MODELS` / `GEMINI_MODEL_PRIORITY` | Dynamic fallback candidates | `gemini_registry.py` | `gemini_client.dart::discoverModelsIfNeeded()` | Non-secret | Migrated |
| `GEMINI_KEY_COOLDOWN_S` | Cooldown after 429 rate limit | `gemini_keys.py` | `gemini_client.dart` (`45s` rate limit / `30m` invalid) | Non-secret | Migrated |
| `DEST_RESOLVER_REGION_HINT` | Default region (`Hyderabad, Telangana, India`) | `destination_resolver.py` | `navigation_config.dart::regionHint` | Non-secret | Migrated |
| `MAP_MATCH_ENABLED`, `MAP_MATCH_MAX_SNAP_M`, `MAP_MATCH_RADIUS_M` | Optional ORS `/snap` (`false` default, `50m`, `350m`) | `map_matcher.py`, `config.py` | `navigation_config.dart` + Settings toggle | Non-secret | Migrated |
| `PLACE_SEARCH_*` (limit, weights, radii `5/10/25`, near/far `25/150`) | Nominatim bounded search & ranking | `place_search.py` | `nominatim_geocoder.dart` + `navigation_config.dart` | Non-secret | Migrated |
| `NAVIGATION_OFF_ROUTE_M` / `REROUTE_M` / `COOLDOWN_S` / `ARRIVAL_RADIUS_M` | `55m` / `90m` / `12s` / `35m` thresholds | `navigation_state.py`, `route_manager.py` | `navigation_service.dart` + `navigation_config.dart` | Non-secret | Migrated |
| `TTS_VOICE_EN` / `TTS_VOICE_HI` / `TTS_VOICE_TE` | `en-GB-RyanNeural` / `hi-IN-MadhurNeural` / `te-IN-MohanNeural` | `tts/engine.py`, `config.py` | `edge_tts_client.dart` | Non-secret | Migrated |
| `VAD_SILENCE_MS` / `VAD_MIN_UTTERANCE_MS` / `VAD_MAX_UTTERANCE_MS` | Voice activity endpointing (`750ms`–`2000ms`, `320ms`, `15s`) | `VoiceController.tsx`, `config.py` | `AudioCaptureBridge.kt` | Non-secret | Migrated |
| `NEXT_PUBLIC_BLUYE_API` | FastAPI dev URL (`http://localhost:8085`) | `dashboard/.env.local` | Optional `fastapi_bridge_url` in `CredentialStore` | Non-secret | Optional dev fallback |
| `STT_MODEL_SIZE` / `PIPER_MODEL_PATH` / `DATA_DIR` / `BLUYE_API_PORT` | Python desktop/Pi local Whisper, Piper & server paths | `config.py` | Replaced by Android SQLite + Gemini STT + Edge-TTS | Non-secret | N/A on standalone Android |

---

## Part E — Current Migration Status (5-Category Separation)

### 1. Implemented and Physically Tested on Realme X7 (`RMX3092` / `VKSGYL65HE5PX4VW`)
- **Horizontal 20:9 Full-Bleed Dragon Cockpit (`bluye_flutter_screen_v3.png`):** Verified edge-to-edge `BluyeAvatar` (`BoxFit.cover`, zero left/right black strips, zero distortion), `Rajdhani` typography, `BluyeStatusBar`, `BluyeSpeedometer` (`000 km/h`, `GEAR`, `ROAD`, `x1000 RPM`), `BluyeVoiceBanner`, and larger `54×54` Mic + `ASK / REACTIONS` controls.
- **Native Android GPS Bridge (`LocationBridge.kt`):** Verified `GPS LIVE` status on Realme X7.
- **Android Keystore (`CredentialStore.kt`):** Compiled and wired for `OPENROUTESERVICE_API_KEY`, `GEMINI_API_KEY_1..7`, and optional FastAPI bridge URL (no secrets bundled in APK).
- **APK Install & Launch:** `app-debug.apk` installed via `adb install -r` and launched `com.bluye.bluye_android/.MainActivity` cleanly.

### 2. Implemented and Unit/Widget Verified (Ready for Live Key/Voice Acceptance Test on Phone)
- **AudioRecord + VAD (`AudioCaptureBridge.kt` + `audio_capture_bridge.dart`):** Implemented 16 kHz mono PCM16 capture + RMS VAD -> WAV; unit-tested pipeline with `FakeAudioCaptureSource`; requires live mic test on Realme X7 once Gemini key is provisioned in Settings.
- **Gemini Multimodal STT + 7-Key Sticky Failover + Toothless `SYSTEM_PROMPT` (`gemini_client.dart`):** Verified 429 failover & `[REACTION:LAUGH]` parsing in `test/voice_and_gemini_test.dart`; requires user-provisioned `GEMINI_API_KEY_1..7` in Android Keystore for live phone conversation.
- **Edge-TTS Direct WebSocket (`edge_tts_client.dart`):** Verified script-based voice selection (`en-GB-RyanNeural`, `hi-IN-MadhurNeural`, `te-IN-MohanNeural`, `ta-IN-PallaviNeural`) in unit tests; requires live network audio playback verification on Realme X7.
- **Voice-Controlled Navigation & Q&A (`navigation_intent_parser.dart` + `navigation_service.dart`):** Verified all 9 commands (`Navigate to Kurnool.`, `Take me to the airport.`, `Navigate to Charminar`, `Start navigation.`, `Cancel navigation.`, `Stop navigation.`, `Where should I turn?`, `Repeat the last navigation instruction.`, `How far is my destination?`) in unit & 20:9 widget tests (`14/14` total passing); requires user-provisioned `OPENROUTESERVICE_API_KEY` in Settings for live routing on phone.
- **SQLite Personal Places & Conversation Memory (`personal_places_store.dart`, `memory_store.dart`):** Active locally on Android.

### 3. Still Available via Original FastAPI Backend (Optional Dev Bridge)
- **FastAPI `/tts` fallback & desktop comparison:** Optional `fastapi_bridge_url` setting allows comparing or falling back to FastAPI over USB tethering.
- **Local Whisper (`faster-whisper`) & Piper:** Python/desktop-only fallback; Android uses Gemini Multimodal STT + Edge-TTS.

### 4. Not Yet Migrated to Standalone Android
- **Real-time Web Search / News / Weather (`SerpAPI`, `Calendarific`, `DuckDuckGo`):** Still FastAPI-only.
- **Full Memory Intelligence V2 semantic vector retrieval (`FAISS` / `SentenceTransformer`) & background consolidation workers:** Android currently uses SQLite turn history + persistent fact table (`bluye_memory.db`).
- **Kotlin Android Phone Controls & Accessibility Actions:** Calling contacts, media playback control, battery query, and Accessibility automation.

### 5. Blocked / Pending User Action Before Live Acceptance Sign-Off
- **Post-install API Key Provisioning on Realme X7:** User must open **Settings** (top-right slider icon) on the Realme X7 and paste their **OpenRouteService API key** and **Gemini API key(s) 1..7** into Android Keystore before running the live two-way **Voice Acceptance Test** (`"Hey Bluye, how are you?"` + voice navigation).
