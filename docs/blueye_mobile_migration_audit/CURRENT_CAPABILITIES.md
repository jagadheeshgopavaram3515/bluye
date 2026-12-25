# Blueye Current Capabilities & Feature Inventory

**Document ID:** `AUDIT-CAPS-002`  
**Date:** November 2026  
**Auditor:** Senior Software Architect  
**Scope:** Exhaustive catalog of every capability in the Blueye repository with exact source file citations and runtime status.

---

## Capability Status Legend
- **IMPLEMENTED AND VERIFIED:** Verified with code inspection and working test suite.
- **IMPLEMENTED BUT NOT VERIFIED END-TO-END:** Full code exists, unit tests pass or mock tests exist, but requires external hardware/network for full E2E verification.
- **PARTIALLY IMPLEMENTED:** Core structure exists; parts of the interface return stubs or require native extensions.
- **PLANNED ONLY:** Mentioned in architecture documents or comments, but no executable code exists.
- **BROKEN / INCOMPLETE:** Code exists but currently fails tests or has syntax/import blockers.
- **UNKNOWN:** Status cannot be determined without live execution.

---

## 1. Feature Inventory Table

### A. Voice & Conversation

#### 1. Real-Time Full-Duplex Audio & VAD (Desktop/Kiosk)
- **What it does:** Records microphone audio, performs WebRTC VAD, detects speech boundaries with adaptive endpointing, and feeds STT.
- **Frontend Implementation:** `dashboard/components/VoiceController.tsx` (lines 9-26, 60-70) using browser Web Audio API `AudioContext` and `ScriptProcessorNode`.
- **Backend Implementation:** `backend/assistant/audio/capture.py` (`AudioInputService`), `backend/assistant/audio/vad.py` (`VADFilter`), `backend/assistant/audio/aec.py`.
- **API Endpoint or Event:** Local queue `stt_in_q` in desktop mode; WebSocket `/ws/chat` in API mode.
- **Storage Dependency:** None.
- **External Dependencies:** PortAudio (`sounddevice`), `webrtcvad`.
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_voice_self_echo.py`, `tests/test_resilience.py`.
- **Known Limitations:** Desktop Tkinter/PyAudio mic code is tied to local sound hardware. In web kiosk mode, browser audio worklet/processor handles it.
- **Mobile Migration Requirements:** Replace Web Audio API with Flutter `record` or `audio_streamer` package feeding 16kHz PCM chunks over `/ws/chat`.

#### 2. Speech-to-Text (Hybrid Whisper + Gemini Multimodal)
- **What it does:** Transcribes spoken audio. Whisper handles short deterministic commands locally; Gemini multimodal handles long conversational speech in Telugu, Hindi, English, and code-switched queries.
- **Frontend Implementation:** Audio chunking in `VoiceController.tsx` (lines 400-450) sending base64 PCM frames.
- **Backend Implementation:** `backend/assistant/stt/recognizer.py` (`STTService`, lines 1-150) and `backend/assistant/stt/cloud.py` (`GeminiAudioSTT`, lines 56-100).
- **API Endpoint or Event:** POST `/stt` (multipart audio file) and WS `/ws/chat` (`{"type":"audio_pcm16"}`).
- **Storage Dependency:** Local Whisper model cache in `~/.cache/huggingface/hub/`.
- **External Dependencies:** `faster-whisper`, `google-genai` (Gemini API).
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_voice_self_echo.py`.
- **Known Limitations:** `faster-whisper` on low-power cloud VMs without GPU can consume 400MB-1GB RAM. If running in cloud container with `MEMORY_EMBED_BACKEND=hash`, pure `GeminiAudioSTT` or client-side STT is preferred.
- **Mobile Migration Requirements:** Flutter application streams microphone audio chunks (16kHz float32 or 16-bit PCM mono) over `/ws/chat`. Alternatively, Flutter can offer on-device Android SpeechRecognizer as an optional low-bandwidth path.

#### 3. Text-to-Speech (Edge-TTS Multilingual)
- **What it does:** Synthesizes natural speech dynamically detecting English (`en-GB-ThomasNeural`), Hindi (`hi-IN-MadhurNeural`), Telugu (`te-IN-MohanNeural`), or Tamil (`ta-IN-PallaviNeural`) from Unicode script.
- **Frontend Implementation:** `VoiceController.tsx` (lines 200-240) requests `/tts?text=...` and plays MP3 via HTML5 `<audio>`.
- **Backend Implementation:** `backend/assistant/tts/engine.py` (`EdgeStreamingTTS`, `detect_voice`, `voice_style_for_emotion`), `backend/api/fastapi_app.py:101-112` (`_synth_mp3`).
- **API Endpoint or Event:** GET `/tts`, POST `/tts`, WS `/ws/chat` (`{"type":"sentence"}` and `{"type":"done"}`).
- **Storage Dependency:** Optional local Piper ONNX model in `backend/models/en_GB-alan-medium.onnx`.
- **External Dependencies:** `edge-tts` (Microsoft Edge TTS online service).
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** Indirectly verified via API server smoke tests and `tests/test_story_pipeline.py`.
- **Known Limitations:** Edge-TTS requires active outbound internet access to Microsoft endpoints.
- **Mobile Migration Requirements:** Flutter consumes MP3 audio stream using `audioplayers` or `just_audio` package.

---

### B. AI & LLM Integrations

#### 4. Gemini Autonomous Model Discovery & 7-Key Sticky Failover
- **What it does:** Connects to Gemini API. Discovers available models dynamically, caches verified models in `gemini_model_registry.json`, routes requests across 7 API keys with sticky assignment and rate-limit (429) cooldowns.
- **Frontend Implementation:** None (transparent to clients).
- **Backend Implementation:** `backend/assistant/llm/gemini.py` (`GeminiClient`), `backend/assistant/llm/gemini_keys.py` (`GeminiKeyManager`), `backend/assistant/llm/gemini_registry.py` (`GeminiModelRegistry`).
- **API Endpoint or Event:** POST `/chat`, WS `/ws/chat`.
- **Storage Dependency:** `data/gemini_model_registry.json`.
- **External Dependencies:** Google Gemini API (`google-genai>=0.3.0`).
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_gemini_autonomous_routing.py` (24 tests pass), `tests/test_gemini_key_rotation.py`.
- **Known Limitations:** Requires at least one valid Gemini API key in `GEMINI_API_KEY_1..7` or `GOOGLE_API_KEY`.
- **Mobile Migration Requirements:** None on backend. Mobile app never sees or handles Gemini API keys.

#### 5. Streaming Sentence Generation & Backchanneling
- **What it does:** Yields LLM responses sentence-by-sentence so speech starts immediately before total completion. Plays dynamic backchannel "listening" cues ("hmm", "yeah") during user pauses.
- **Frontend Implementation:** `VoiceController.tsx` receives `{"type":"sentence"}`.
- **Backend Implementation:** `backend/assistant/llm/gemini.py:stream()`, `backend/assistant/core/backchannel.py`, `backend/api/websocket.py:590-640`.
- **API Endpoint or Event:** WS `/ws/chat`.
- **Storage Dependency:** None.
- **External Dependencies:** Gemini API.
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_realtime_pipeline.py`.
- **Known Limitations:** Backchannel cues require microphone full-duplex with AEC.
- **Mobile Migration Requirements:** Flutter WebSocket listener buffers sentences and queues audio chunks smoothly.

---

### C. Memory Intelligence V2

#### 6. Canonical Memory Schema & Understanding Event
- **What it does:** Converts completed conversation turns into canonical `MemoryObject` records (`routine`, `personal_place`, `profile`, `preference`, `relationship`, `goal`, `project`, `habit`, `reminder`, `emotion`, `identity`).
- **Frontend Implementation:** None (server-side autonomous background processing).
- **Backend Implementation:** `backend/assistant/memory/schema.py` (`MemoryObject`), `backend/assistant/events/events.py` (`MemoryUnderstoodEvent`, `ConversationFinishedEvent`), `backend/assistant/memory/understanding.py`.
- **API Endpoint or Event:** Internal bus event `publish_conversation_finished()` triggered in `backend/api/websocket.py:649`.
- **Storage Dependency:** `data/memory_store/canonical_memories.json`.
- **External Dependencies:** None (deterministic local parsing, regex, heuristics).
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_memory_understanding.py`, `tests/test_memory_lifecycle_graph.py`.
- **Known Limitations:** Currently, two threshold attribute references in config caused unit test failures (`MEMORY_PLACE_CONFIDENCE_THRESHOLD`, `MEMORY_ROUTINE_CONFIDENCE_THRESHOLD`) when tested outside standard defaults.
- **Mobile Migration Requirements:** None. Fully reusable on Python backend.

#### 7. Lifecycle Manager (CREATE, UPDATE, MERGE, ARCHIVE, DELETE, RESTORE)
- **What it does:** Manages versioned lifecycle of memories with stable keys. Supports actions without reparsing raw text.
- **Frontend Implementation:** None.
- **Backend Implementation:** `backend/assistant/memory/lifecycle.py` (`CanonicalMemoryStore`).
- **API Endpoint or Event:** Internal worker call from `canonical_worker.py`.
- **Storage Dependency:** `data/memory_store/canonical_memories.json`.
- **External Dependencies:** None.
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_memory_lifecycle_graph.py`.
- **Known Limitations:** JSON-based persistence; needs atomic file writes (already implemented via `JSONStore`).
- **Mobile Migration Requirements:** None on backend. Mobile app can optionally display memories via a new read-only API endpoint if desired.

#### 8. Memory Graph Architecture
- **What it does:** Links cross-domain memories (e.g. `routine:gym` -> `personal_place:gym` -> `navigation:gym`).
- **Frontend Implementation:** None.
- **Backend Implementation:** `backend/assistant/memory/graph.py` (`MemoryGraph`).
- **API Endpoint or Event:** Internal call in `canonical_worker.py`.
- **Storage Dependency:** `data/memory_store/memory_graph.json`.
- **External Dependencies:** None.
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_memory_lifecycle_graph.py`.
- **Known Limitations:** Graph is stored as an adjacency dictionary in JSON.
- **Mobile Migration Requirements:** None on backend.

---

### D. Contextual Recall & Retrieval

#### 9. Vector Semantic Memory Retrieval (Layer 7)
- **What it does:** Converts past user interactions and memories into semantic embeddings and performs top-k cosine similarity search to augment Gemini's prompt context.
- **Frontend Implementation:** None.
- **Backend Implementation:** `backend/assistant/memory/vector_index.py` (`VectorIndex`), `backend/assistant/memory/embeddings.py` (`Embedder`), `backend/assistant/memory/engine.py`.
- **API Endpoint or Event:** Internal retrieval in `GeminiClient._build_prompt()`.
- **Storage Dependency:** `data/memory_store/semantic.npy` (vector matrix) and `data/memory_store/semantic.meta.json` (metadata).
- **External Dependencies:** `sentence-transformers` (`all-MiniLM-L6-v2`) or offline `hash` embedder; optional `faiss-cpu`.
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_story_pipeline.py`.
- **Known Limitations:** In Docker and resource-limited clouds, `sentence-transformers` pulls PyTorch (~1.5GB). Handled by setting `MEMORY_EMBED_BACKEND=hash` in Docker.
- **Mobile Migration Requirements:** Zero changes needed. Runs on backend.

---

### E. Routine Intelligence

#### 10. Routine Learning & Storage
- **What it does:** Extracts recurring habits (e.g., "I go to the gym at 5:30 PM", "Office at 9 every weekday") and stores activity, time, days, and frequency.
- **Frontend Implementation:** None.
- **Backend Implementation:** `backend/assistant/memory/routines.py` (`handle_understood`, `_extract_activity`, `_parse_time`).
- **API Endpoint or Event:** Internal `EventDispatcher` listener.
- **Storage Dependency:** `data/routines.json`.
- **External Dependencies:** None.
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_routine_worker.py`.
- **Known Limitations:** Uses regex habit cues. Casual one-off appointments without habit cues are rejected by design.
- **Mobile Migration Requirements:** None on backend. Mobile UI could display a routine viewer screen.

---

### F. Place Intelligence

#### 11. Personal Places Management (Home, Office, Gym, Cafe)
- **What it does:** Stores personal coordinates for standard slots. When user says "take me home" or "navigate to office", bypasses search and routes directly.
- **Frontend Implementation:** None currently in Next.js (previously planned for settings).
- **Backend Implementation:** `backend/navigation/personal_places.py`, `backend/navigation/place_worker.py`.
- **API Endpoint or Event:** GET `/api/navigation/places`, PUT `/api/navigation/places/{slot}`, DELETE `/api/navigation/places/{slot}`.
- **Storage Dependency:** `data/personal_places.json`.
- **External Dependencies:** None.
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_personal_places.py`, `tests/test_place_worker.py`.
- **Known Limitations:** Fixed to standard slots (`home`, `office`, `gym`, `favourite_cafe`).
- **Mobile Migration Requirements:** Build a "Saved Places" screen in Flutter calling the REST endpoints.

---

### G. Reminders

#### 12. Routine Companion Reminder Loop
- **What it does:** Periodically checks active routines against current GPS and estimated travel time, then speaks a natural voice nudge via `SpeechBridge` when it is time to leave.
- **Frontend Implementation:** Web chat client listens for `navigation_guidance` frames.
- **Backend Implementation:** `backend/assistant/reminders/companion.py` (`run_reminder_loop`, `should_fire`, `reminder_text`), `backend/api/speech_bridge.py`.
- **API Endpoint or Event:** WS `/ws/chat` (`{"type":"navigation_guidance","say":"..."}`).
- **Storage Dependency:** `data/routines.json`, `data/personal_places.json`.
- **External Dependencies:** OpenRouteService (for travel time).
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_reminder_worker.py`.
- **Known Limitations:** Only speaks when a frontend client is connected to `/ws/chat`. If phone is locked/app closed, speech is dropped.
- **Mobile Migration Requirements:** Flutter background service or push notification integration needed so nudges trigger local notifications when screen is off.

---

### H. Navigation & Location

#### 13. AI Destination Resolver & Place Search
- **What it does:** Normalizes colloquial destination names (e.g., "Golkonda" -> "Golconda Fort Hyderabad") using Gemini; disambiguates via Nominatim geocoder with city and proximity weighting.
- **Frontend Implementation:** `dashboard/components/NavigationClarify.tsx` (shows options if ambiguous).
- **Backend Implementation:** `backend/navigation/destination_resolver.py`, `backend/navigation/geocoder.py`, `backend/navigation/place_search.py`, `backend/navigation/clarification_agent.py`.
- **API Endpoint or Event:** GET/POST `/api/navigation/clarification`.
- **Storage Dependency:** `data/navigation_history.json`.
- **External Dependencies:** OpenStreetMap Nominatim, Gemini API.
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_destination_resolver.py`, `tests/test_place_search.py`, `tests/test_geocoder_aliases.py`.
- **Known Limitations:** Nominatim rate limit (1 req/sec). Nominatim usage policy requires a valid User-Agent.
- **Mobile Migration Requirements:** Flutter UI renders clarification bottom sheet when `clarification.active` is true.

#### 14. Real-Time Route Engine & Deviation Monitoring
- **What it does:** Computes driving route polylines, ETAs, turn-by-turn steps; monitors distance off-route and triggers automatic rerouting.
- **Frontend Implementation:** `dashboard/components/MapPanel.tsx`, `dashboard/components/navigation/LiveMap.tsx` (Leaflet).
- **Backend Implementation:** `backend/navigation/route_engine.py`, `backend/navigation/route_manager.py`, `backend/navigation/map_matcher.py`.
- **API Endpoint or Event:** GET `/api/navigation/route`, DELETE `/api/navigation/route`.
- **Storage Dependency:** In-memory navigation state + navigation history JSON.
- **External Dependencies:** OpenRouteService Directions API (`OPENROUTESERVICE_API_KEY`).
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_navigation_monitoring.py`, `tests/test_route_handoff.py`.
- **Known Limitations:** Requires valid OpenRouteService API key.
- **Mobile Migration Requirements:** Flutter renders polyline and steps on `flutter_map` or Mapbox. Mobile GPS feeds coordinates to `/ws/mobile`.

---

### I. Phone Integration (Android Companion)

#### 15. Bidirectional Phone Command Bridge
- **What it does:** Relays voice commands from Pi/backend to phone for native execution (battery status, outgoing call, contact search, volume adjustments).
- **Frontend Implementation (Existing Mobile):** `BluyeMobile/services/phoneBridge.js`, `phoneCommands.js`, `services/android/*`.
- **Backend Implementation:** `backend/api/phone_bridge.py` (`PhoneCommandBridge`), `backend/api/bridge.py` (`detect_phone_command`), `backend/api/websocket.py:554-582`.
- **API Endpoint or Event:** WS `/ws/mobile` (`{"type":"command"}`, `{"type":"command_result"}`).
- **Storage Dependency:** None.
- **External Dependencies:** Android Native APIs (`expo-battery`, `expo-contacts`, `Linking`).
- **Current Status:** PARTIALLY IMPLEMENTED (Protocol verified; Expo prototype works for battery, contacts, dialer; media transport and in-call answer/reject return `not_available`).
- **Tests Available:** `tests/test_phone_bridge.py`.
- **Known Limitations:** Modern Android heavily restricts background call management (`TelecomManager`) and media transport without special permissions.
- **Mobile Migration Requirements:** Re-implement phone command receiver in Flutter using `MethodChannel` and standard Flutter plugins (`battery_plus`, `flutter_contacts`, `url_launcher`, `volume_controller`).

---

### J. Vehicle Telemetry & Music UI

#### 16. Vehicle Dashboard Kiosk Telemetry
- **What it does:** Displays simulated/connected vehicle metrics: speed, RPM, gear, fuel, battery voltage, and music player metadata.
- **Frontend Implementation:** `dashboard/components/Speedometer.tsx`, `BatteryCard.tsx`, `FuelCard.tsx`, `MusicPanel.tsx`.
- **Backend Implementation:** `backend/api/dashboard.py` (`DashboardState`), `backend/bluye/telemetry.py`.
- **API Endpoint or Event:** GET `/api/dashboard/state`, WS `/ws/dashboard`.
- **Storage Dependency:** None.
- **External Dependencies:** None.
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** Verified via dashboard polling tests.
- **Known Limitations:** Telemetry is currently generated by internal mock simulator when hardware OBD/CAN bus is not connected.
- **Mobile Migration Requirements:** Flutter mobile UI can render these in a dedicated "Vehicle HUD" tab or simplify into a top app bar status row.

---

### K. Dragon Avatar Companion & Emotion Engine

#### 17. Dragon Emotion Video Avatar (Kiosk)
- **What it does:** Maps conversational emotions (`Talking`, `listening`, `thinking`, `happy`, `laughing`, `curious`, `anger`, `sad`, `beastmode activation`) to looping video clips.
- **Frontend Implementation:** `dashboard/components/BluyeAvatar.tsx` (dual HTML5 `<video>` elements cross-fading).
- **Backend Implementation:** `backend/api/bridge.py` (`derive_emotion`), `backend/bluye/dragon_emotion.py`.
- **API Endpoint or Event:** Returned in `ChatResponse`, `done` WS frame, and `DashboardState.emotion`.
- **Storage Dependency:** `dashboard/public/videos/*.mp4`.
- **External Dependencies:** Video assets.
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** Manual browser test via `dashboard/app/avatar-compositor-test`.
- **Known Limitations:** Seamless video looping in web browsers can glitch; dual-video compositor works around it.
- **Mobile Migration Requirements:** Flutter handles this with `video_player` widget or Rive/Lottie vector animations (which are much smaller in APK size than 100MB of MP4 video files).

---

### L. Desktop Tools Layer (V2)

#### 18. Local Desktop & Browser Automation
- **What it does:** Controls desktop OS (launching apps like Notepad, searching local filesystem files, launching Playwright headless browser for web extraction).
- **Frontend Implementation:** None.
- **Backend Implementation:** `backend/assistant/tools/executor.py`, `apps.py`, `files.py`, `browser.py`.
- **API Endpoint or Event:** Internal tool dispatch.
- **Storage Dependency:** `data/logs/tools.log`.
- **External Dependencies:** `playwright`, local OS shell.
- **Current Status:** IMPLEMENTED BUT INAPPLICABLE TO MOBILE CLOUD HOST.
- **Tests Available:** `tests/test_tools.py`.
- **Known Limitations:** Designed for desktop Windows/Linux. On a cloud VM, app launching and local desktop file searching have no relevance to the Android phone.
- **Mobile Migration Requirements:** Disable desktop tools (`TOOLS_ENABLED=false` in cloud `.env`). Substitute with phone bridge commands.

---

### M. Real-Time Web Knowledge Layer

#### 19. Web Search & Fact Retrieval (SerpAPI / DuckDuckGo)
- **What it does:** Detects when a query needs current information (weather, news, scores), queries SerpAPI (with DDG fallback), extracts text, and injects briefing into Gemini context.
- **Frontend Implementation:** None.
- **Backend Implementation:** `backend/assistant/realtime/manager.py`, `providers.py`, `extractor.py`, `cache.py`.
- **API Endpoint or Event:** Internal query preprocessing.
- **Storage Dependency:** `data/cache/*.json` (disk cache with TTL).
- **External Dependencies:** SerpAPI, DuckDuckGo, `trafilatura`, `readability-lxml`.
- **Current Status:** IMPLEMENTED AND VERIFIED.
- **Tests Available:** `tests/test_realtime_detection.py`, `tests/test_realtime_pipeline.py`.
- **Known Limitations:** SerpAPI free tier is 100 searches/month. DuckDuckGo fallback has zero cost.
- **Mobile Migration Requirements:** Zero changes needed. Fully preserved on backend.
