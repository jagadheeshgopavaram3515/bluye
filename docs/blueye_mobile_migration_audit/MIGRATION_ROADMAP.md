# Phased Flutter Migration & Deployment Roadmap

**Document ID:** `AUDIT-ROAD-013`  
**Date:** November 2026  
**Auditor:** Senior Software Architect & Lead Delivery Manager  
**Scope:** Step-by-step phased engineering roadmap from repository baseline to Google Play Store production release.

---

## Roadmap Overview

```
Phase 0 ──► Phase 1 ──► Phase 2 ──► Phase 3 ──► Phase 4 ──► Phase 5
 Audit      Backend     Cloud Host  Flutter      WS & Auth   Voice HUD
 Baseline   Prep        & TLS       Foundation   Protocol    (Mic/TTS)
                                                                 │
Phase 10 ◄── Phase 9 ◄── Phase 8 ◄── Phase 7 ◄── Phase 6 ◄──────┘
Play Store  Road QA     Bkgd GPS     Native       Memory &
Release     & Reconn    Foreground   Bridge       Navigation
```

---

## Phase 0: Baseline Audit & Test Suite Health
- **Objective:** Establish clean baseline verification without modifying runtime code.
- **Files Involved:** `tests/*.py`, `backend/assistant/config.py`.
- **Expected Work:**
  - Audit existing test suite (completed: 248 passed, 9 failed due to missing test threshold attributes).
  - Document all active capabilities and verify external API dependencies.
- **Acceptance Criteria:** Baseline audit documents complete; verified zero PostgreSQL / LangGraph dependencies.
- **Tests Required:** `pytest tests/` baseline pass.

---

## Phase 1: Backend Cloud Preparation
- **Objective:** Prepare the Python backend for headless cloud execution without breaking local desktop features.
- **Files Involved:** `backend/assistant/config.py`, `backend/api/fastapi_app.py`, `docker/Dockerfile`, `docker/docker-compose.yml`.
- **Expected Work:**
  - Add default confidence threshold constants (`MEMORY_PLACE_CONFIDENCE_THRESHOLD`, `MEMORY_ROUTINE_CONFIDENCE_THRESHOLD`) in `config.py` so memory tests pass cleanly.
  - Set `TOOLS_ENABLED=false` for cloud deployment.
  - Add optional Bearer Token authentication header check to FastAPI.
  - Verify Docker image builds cleanly for `linux/arm64` and `linux/amd64`.
- **Risks:** Accidentally breaking local voice pipeline. (Mitigate by keeping changes strictly in configuration defaults).
- **Acceptance Criteria:** `docker build -f docker/Dockerfile -t bluye-backend .` builds successfully; all memory tests pass.
- **Tests Required:** `pytest tests/test_memory_understanding.py`, `tests/test_gemini_autonomous_routing.py`.

---

## Phase 2: Cloud Deployment & Persistent Volume
- **Objective:** Provision Oracle Cloud Always Free VM and deploy backend behind secure HTTPS/WSS.
- **Infrastructure Involved:** Oracle Cloud Compute (Ampere A1, 4 OCPU, 24 GB RAM, Ubuntu 24.04), Caddy Reverse Proxy, Docker.
- **Expected Work:**
  - Provision OCI VM and assign static public IPv4.
  - Mount persistent volume to `/opt/blueye/data`.
  - Install Docker & Caddy.
  - Configure Caddy with DuckDNS domain (`blueye.duckdns.org`) for automatic Let's Encrypt TLS.
  - Launch container: `docker run -d --restart unless-stopped -p 8080:8080 -v /opt/blueye/data:/app/data --env-file backend/.env bluye-backend`.
- **Acceptance Criteria:** `curl https://blueye.duckdns.org/health` returns `{"status":"ok"}` over public internet with valid SSL.
- **Tests Required:** End-to-end WebSocket connection test using `wscat -c wss://blueye.duckdns.org/ws/chat`.

---

## Phase 3: Flutter Project Foundation
- **Objective:** Create the native Flutter mobile repository and base presentation architecture.
- **Files Involved:** `android/`, `lib/main.dart`, `lib/core/theme/`, `lib/features/`.
- **Dependencies:** `flutter_riverpod`, `go_router`, `flutter_svg`, `video_player`.
- **Expected Work:**
  - Initialize clean Flutter project: `flutter create --org com.blueye.assistant blueye_mobile`.
  - Configure Android SDK 34 (UpsideDownCake) target and minimum SDK 26 (Android 8.0).
  - Implement Blueye dark cockpit design system (deep cyan accents, amber alerts, dark slate background).
  - Build dragon avatar player widget displaying looping MP4 emotion animations.
- **Acceptance Criteria:** App compiles and runs at 60 FPS on Android phone; displays dragon idle loop.
- **Tests Required:** Flutter widget tests for navigation and theme rendering.

---

## Phase 4: Authentication & Network Client Layer
- **Objective:** Establish robust, auto-reconnecting REST and WebSocket connections.
- **Files Involved:** `lib/core/network/api_client.dart`, `lib/core/network/ws_client.dart`.
- **Dependencies:** `dio`, `web_socket_channel`, `flutter_secure_storage`, `connectivity_plus`.
- **Expected Work:**
  - Implement Dio REST client communicating with `https://blueye.duckdns.org`.
  - Implement WebSocket client for `/ws/chat` with 25-second heartbeat ping and automatic exponential backoff reconnection.
  - Implement `/ws/dashboard` state listener.
- **Acceptance Criteria:** App connects to cloud backend, recovers seamlessly when airplane mode is toggled, and receives dashboard state deltas.
- **Tests Required:** Network mock unit tests for disconnect/reconnect cycles.

---

## Phase 5: Voice Conversation Engine (Mic, Streaming, TTS)
- **Objective:** Enable hands-free voice dialogue on the phone.
- **Files Involved:** `lib/core/audio/`, `lib/features/voice/`.
- **Dependencies:** `record: ^5.1.2`, `just_audio: ^0.9.36`, `permission_handler`.
- **Expected Work:**
  - Microphone capture: Stream 16kHz 16-bit linear PCM from `record` into base64 frames over `/ws/chat`.
  - Client VAD: Detect speech onset (RMS > 0.035) and trailing silence (650 ms).
  - Audio playback: Stream Edge-TTS MP3 chunks via `just_audio` as sentences arrive.
  - Barge-in: Halt audio player instantly when user speaks interrupt words.
- **Acceptance Criteria:** User speaks in English or Telugu ("Fuel entha undi?"); Blueye replies in spoken audio within 1.2 - 1.8 seconds.
- **Tests Required:** Real-device audio latency and script detection validation.

---

## Phase 6: Navigation & Memory Intelligence Integration
- **Objective:** Deliver interactive navigation maps and personal place routing.
- **Files Involved:** `lib/features/navigation/`, `lib/features/memory/`.
- **Dependencies:** `flutter_map: ^6.1.0`, `latlong2: ^0.9.0`.
- **Expected Work:**
  - Render OpenStreetMap tiles with route polyline decoded from `/api/navigation/route`.
  - Render turn guidance banner (road name, next turn icon, ETA, distance).
  - Clarification bottom sheet: Prompts user when ambiguous locations are requested.
  - Saved places screen: View and edit Home, Office, Gym coordinates.
- **Acceptance Criteria:** Spoken command "Take me to Golconda Fort" calculates route, renders polyline on map, and speaks initial departure guidance.
- **Tests Required:** E2E route activation and clarification flow.

---

## Phase 7: Android Native Phone Bridge
- **Objective:** Connect hands-free Android system actions to backend voice commands.
- **Files Involved:** `lib/native/phone_bridge_handler.dart`, `android/app/src/main/kotlin/`.
- **Dependencies:** `battery_plus`, `flutter_contacts`, `url_launcher`, `volume_controller`.
- **Expected Work:**
  - Connect phone to `/ws/mobile`.
  - Handle `battery.status`: Return current percentage and charging state.
  - Handle `call.dial`: Look up contact via `flutter_contacts` and open dialer via `url_launcher("tel:<number>")`.
  - Handle `music.volume_up` / `volume_down`: Adjust device media volume.
- **Acceptance Criteria:** Asking "What's my phone battery?" speaks true phone battery level; "Call Dad" opens phone dialer with Dad's number.
- **Tests Required:** Unit tests for command handler routing.

---

## Phase 8: Background GPS & Riding Mode
- **Objective:** Maintain continuous navigation and location streaming while the phone is locked.
- **Files Involved:** `lib/native/background_service.dart`, `android/app/src/main/AndroidManifest.xml`.
- **Dependencies:** `flutter_background_service`, `geolocator`.
- **Expected Work:**
  - Launch Android Foreground Service with type `location` and persistent notification.
  - Stream GPS updates over `/ws/mobile` every 2-5 seconds.
  - Support automatic rerouting when user misses a turn while phone is locked.
- **Acceptance Criteria:** Phone locked in pocket; route progress updates on cloud server; off-route deviation triggers spoken reroute alert.
- **Tests Required:** 30-minute riding road test.

---

## Phase 9: Road Performance & Hardening
- **Objective:** Stress-test system under real-world riding conditions (cellular dead zones, wind noise, high latency).
- **Expected Work:**
  - Tune microphone input sensitivity and noise threshold for motorcycle helmet intercoms.
  - Verify rapid reconnection after cellular cell tower handovers.
  - Validate Gemini 7-key failover when roaming or under network throttling.
- **Acceptance Criteria:** Zero app crashes over a 2-hour riding session; clean reconnection after passing through signal dead zones.

---

## Phase 10: Google Play Store Release
- **Objective:** Package, sign, and publish the application on Google Play Store for personal distribution.
- **Expected Work:**
  - Generate release Android keystore and configure Gradle signing.
  - Draft Privacy Policy hosted on GitHub Pages disclosing mic, location, and contacts usage.
  - Configure Google Play Console listing (Title: *Blueye — AI Ride Companion*).
  - Submit Android App Bundle (`.aab`) to Internal / Closed Testing track.
- **Acceptance Criteria:** App accepted and downloadable from Google Play Store.
