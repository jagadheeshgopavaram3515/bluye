# Blueye API & WebSocket Contracts Specification

**Document ID:** `AUDIT-API-006`  
**Date:** November 2026  
**Auditor:** Senior Software Architect & API Designer  
**Scope:** Complete contract inventory for all HTTP REST and WebSocket communication channels between the backend and mobile clients.

---

## 1. HTTP REST Endpoints

### 1. Health & Status
#### `GET /health`
- **Description:** Returns basic health and beast mode state.
- **Request:** None.
- **Response (200 OK):**
  ```json
  {
    "status": "ok",
    "mode": "normal"
  }
  ```

---

### 2. Conversational Chat (REST Alternative)
#### `POST /chat`
- **Description:** Synchronous non-streaming conversation turn. Returns full response with emotion and language analysis.
- **Request Body (`application/json`):**
  ```json
  {
    "message": "What is the capital of Telangana?"
  }
  ```
- **Response (200 OK):**
  ```json
  {
    "reply": "The capital of Telangana is Hyderabad.",
    "emotion": "curious",
    "language": "en",
    "mode": "normal"
  }
  ```
- **Beast Mode Response:**
  ```json
  {
    "command": "beast_activation",
    "mode": "beast"
  }
  ```

---

### 3. Speech-to-Text (STT) File Upload
#### `POST /stt`
- **Description:** Accepts multipart audio file upload (wav, mp3, flac, ogg) and returns transcription.
- **Request:** `multipart/form-data` with form field `file`.
- **Response (200 OK):**
  ```json
  {
    "transcript": "Fuel entha undi?",
    "language": "te"
  }
  ```

---

### 4. Text-to-Speech (TTS) Synthesis
#### `GET /tts?text={text}&turn_id={turn_id}` or `POST /tts`
- **Description:** Synthesizes Edge-TTS audio using auto-detected language script.
- **POST Request Body (`application/json`):**
  ```json
  {
    "text": "Clear roads ahead. Let's ride!",
    "turn_id": "TURN-0001"
  }
  ```
- **Response (200 OK):** Binary MP3 stream (`Content-Type: audio/mpeg`).
- **Response (503 Service Unavailable):** Text error if Edge-TTS fails.

---

### 5. Dashboard State
#### `GET /api/dashboard/state`
- **Description:** Returns complete snapshot of telemetry, navigation, and assistant status for cold-start or reconnect recovery.
- **Response (200 OK):**
  ```json
  {
    "state": "idle",
    "turn_id": null,
    "state_revision": 12,
    "emotion": "idle-default",
    "mode": "normal",
    "reply": "Clear roads ahead. Let's ride!",
    "user_text": "",
    "assistant_text": "Clear roads ahead. Let's ride!",
    "music_active": false,
    "speed": 0,
    "rpm": 1200,
    "gear": 0,
    "song": "",
    "artist": "",
    "playing": false,
    "fuel": 85,
    "battery": 12.6,
    "nav_active": false,
    "navigation": {
      "status": "idle",
      "destination": "",
      "next_turn": "",
      "distance": "",
      "road": "",
      "remaining": "",
      "eta": "",
      "progress": 0,
      "current_segment": "",
      "polyline": [],
      "current_position": null,
      "destination_position": null
    }
  }
  ```

---

### 6. Mobile GPS Diagnostics & Location
#### `GET /api/mobile/location`
- **Response (200 OK):**
  ```json
  {
    "connected": true,
    "latitude": 17.385044,
    "longitude": 78.486671,
    "speed": 12.4,
    "heading": 180.0,
    "accuracy": 4.5,
    "last_update": 1731075600.0
  }
  ```

#### `GET /api/mobile/gps-status`
- **Response (200 OK):**
  ```json
  {
    "available": true,
    "status": "available",
    "last_update_age_seconds": 1.2,
    "last_update_timestamp": "2026-11-08T14:20:00Z",
    "timeout_seconds": 20.0,
    "connected": true,
    "mobile_connected": true,
    "websocket_connected": true,
    "latitude": 17.385044,
    "longitude": 78.486671,
    "reason": null
  }
  ```

---

### 7. Navigation & Routing
#### `GET /api/navigation/route`
- **Response (200 OK):**
  ```json
  {
    "active": true,
    "destination": "Golconda Fort",
    "destination_lat": 17.3833,
    "destination_lon": 78.4011,
    "distance": "8.4 km",
    "distance_m": 8420,
    "duration": "22 min",
    "eta": "4:15 PM",
    "next_instruction": "Turn left onto Inner Ring Road",
    "progress": 15,
    "polyline": [[17.385, 78.486], [17.384, 78.480]],
    "bbox": [[17.38, 78.40], [17.39, 78.49]],
    "steps": [
      {
        "instruction": "Turn left onto Inner Ring Road",
        "distance": 450,
        "duration": 60,
        "name": "Inner Ring Road"
      }
    ],
    "route_status": "navigating",
    "clarification": {
      "active": false,
      "options": []
    }
  }
  ```

#### `DELETE /api/navigation/route`
- **Description:** Clears active route.
- **Response (200 OK):** Empty/idle route snapshot.

#### `GET /api/navigation/clarification` & `POST /api/navigation/clarification`
- **POST Request Body:** `{"index": 0}` (chooses clarification candidate).

---

### 8. Personal Places
#### `GET /api/navigation/places`
- **Response (200 OK):**
  ```json
  {
    "slots": ["home", "office", "gym", "favourite_cafe"],
    "places": {
      "home": {"name": "Home", "latitude": 17.361, "longitude": 78.432},
      "office": {"name": "Hitec City Office", "latitude": 17.443, "longitude": 78.377}
    }
  }
  ```

#### `PUT /api/navigation/places/{slot}`
- **Request Body:**
  ```json
  {
    "name": "Gold's Gym",
    "latitude": 17.412,
    "longitude": 78.451
  }
  ```

---

## 2. WebSocket Protocols

### 1. Primary Chat & Voice Stream (`/ws/chat`)

This is the primary voice interaction channel.

#### Client -> Server Frames (JSON):
1. **Audio PCM Stream:**
   ```json
   {
     "type": "audio_pcm16",
     "sample_rate": 16000,
     "data": "<base64 encoded 16kHz float32 or int16 PCM>",
     "turn_id": "TURN-0001"
   }
   ```
2. **Text Message:**
   ```json
   {
     "type": "text",
     "message": "What is my next reminder?"
   }
   ```
3. **Heartbeat:**
   ```json
   {
     "type": "ping"
   }
   ```

#### Server -> Client Frames (JSON):
1. **Transcription Result:**
   ```json
   {
     "type": "transcript",
     "text": "What is my next reminder?"
   }
   ```
2. **Streamed Sentence Chunk (Desktop-speed speech playback):**
   ```json
   {
     "type": "sentence",
     "index": 0,
     "text": "Your gym routine is scheduled for 5:30 PM.",
     "turn_id": "TURN-0001"
   }
   ```
3. **Turn Completed:**
   ```json
   {
     "type": "done",
     "turn_id": "TURN-0001",
     "reply": "Your gym routine is scheduled for 5:30 PM.",
     "emotion": "curious",
     "avatar_emotion": "Talking",
     "language": "en",
     "mode": "normal"
   }
   ```
4. **Beast Command:**
   ```json
   {
     "type": "command",
     "command": "beast_activation",
     "mode": "beast",
     "say": "Beast mode activated.",
     "turn_id": "TURN-0001"
   }
   ```
5. **Background Navigation / Reminder Guidance:**
   ```json
   {
     "type": "navigation_guidance",
     "say": "In 300 meters, turn right onto Main Road.",
     "turn_id": "NAV-0042"
   }
   ```

---

### 2. State Broadcast Stream (`/ws/dashboard`)
Passive push channel. Server pushes complete snapshot upon initial connection, then pushes JSON delta on every state change. Client sends nothing back.

---

### 3. Mobile GPS & Phone Command Channel (`/ws/mobile`)
Bidirectional channel between the Android phone and the backend.

#### Phone -> Server:
1. **Live GPS Frame (every 1-5 seconds):**
   ```json
   {
     "type": "gps_update",
     "latitude": 17.385044,
     "longitude": 78.486671,
     "speed": 11.2,
     "heading": 90.0,
     "accuracy": 3.8,
     "timestamp": 1731075600.0
   }
   ```
2. **Command Execution Result:**
   ```json
   {
     "type": "command_result",
     "cmd_id": "c7",
     "status": "success",
     "battery": 78,
     "charging": false
   }
   ```
3. **Phone Native Event (e.g., Incoming Call):**
   ```json
   {
     "type": "phone_event",
     "event": "incoming_call",
     "name": "Dad"
   }
   ```

#### Server -> Phone:
1. **Execute Android Command:**
   ```json
   {
     "type": "command",
     "cmd_id": "c7",
     "action": "battery.status"
   }
   ```
   *Supported Actions:*
   - `battery.status`
   - `music.volume_up`, `music.volume_down`
   - `music.play`, `music.pause`, `music.resume`, `music.next`, `music.previous`
   - `call.dial` (params: `{"target": "Mom"}`)
   - `contacts.search` (params: `{"query": "John"}`)
