# Blueye Complete Voice Pipeline Audit

**Document ID:** `AUDIT-VOICE-004`  
**Date:** November 2026  
**Auditor:** Senior Software Architect & Audio DSP Specialist  
**Scope:** End-to-end tracing of microphone capture, voice activity detection, speech recognition, LLM generation, text-to-speech synthesis, and audio playback.

---

## 1. Executive Summary of Voice Pipeline

The Blueye voice pipeline is designed for **low latency**, **multilingual dialogue (English, Hindi, Telugu, Tamil, and Hinglish code-switching)**, and **interruptibility (barge-in)**.

Tracing the code reveals that:
1. **Google Cloud Speech-to-Text (`google-cloud-speech`) is NOT used.**  
   The cloud STT implementation (`backend/assistant/stt/cloud.py`) uses **Gemini 2.5 / Flash multimodal audio** via `google.genai.types.Part.from_bytes(data=wav, mime_type="audio/wav")`.
2. **Local STT is `faster-whisper` (CTranslate2)** (`backend/assistant/stt/recognizer.py`).
3. **TTS is Microsoft Edge-TTS** (`backend/assistant/tts/engine.py`), which generates natural MP3 streaming audio at zero API cost.
4. **The entire voice turn is orchestrated through WebSocket `/ws/chat`** (`backend/api/websocket.py`).

---

## 2. Hop-by-Hop Pipeline Trace

```
[Mobile Device / Flutter]
  │
  │ 1. Mic Capture: 16 kHz, 16-bit Mono PCM
  │ 2. Client-side VAD (RMS Energy Gate + Silence Timer)
  │ 3. Send over WS /ws/chat: {"type":"audio_pcm16", "data":"<base64>"}
  ▼
[FastAPI Server: /ws/chat]
  │
  │ 4. Base64 Decode & Validation (_has_real_speech)
  │ 5. Transcribe Audio:
  │    - If HYBRID_STT=true: GeminiAudioSTT (multimodal WAV)
  │    - If HYBRID_STT=false / fallback: faster-whisper (CTranslate2)
  │    Output: transcript text (e.g., "Fuel entha undi?" or "Navigate to Golconda")
  ▼
[Brain: Intent & LLM Generation]
  │
  │ 6. Fast Intent Matchers (Zero LLM calls):
  │    - Beast Mode toggle: bridge.detect_beast_command()
  │    - Android Phone command: bridge.detect_phone_command() -> phone_bridge.send_command()
  │    - Navigation start/stop: bridge.detect_navigation_intent()
  │ 7. If Conversational -> GeminiClient.stream(message)
  │    - Autonomous model & 7-key failover
  │    - RAG / Real-time search injected if needed
  │    - Long-term memory context injected
  │ 8. Sentence Chunking: yields individual sentences as generated
  ▼
[FastAPI Server: Streaming Response]
  │
  │ 9. Emits WS frames:
  │    - {"type":"sentence", "index":0, "text":"..."}
  │    - {"type":"done", "reply":"...", "emotion":"...", "language":"..."}
  ▼
[TTS Synthesis: Edge-TTS]
  │
  │ 10. Client calls GET /tts?text=... or POST /tts
  │     - Script Detector inspects Unicode blocks (Devanagari/Telugu/Latin)
  │     - Selects voice: te-IN-MohanNeural / hi-IN-MadhurNeural / en-GB-ThomasNeural
  │     - Synthesizes MP3 byte stream
  ▼
[Mobile Device / Flutter: Audio Output]
  │
  │ 11. Plays MP3 chunk via audioplayers / just_audio
  │ 12. Listens for user interruption (Barge-in: "stop", "wait", "aagu", "ruko")
```

---

## 3. End-to-End Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Flutter as Flutter App (Phone)
    participant WS as FastAPI (/ws/chat)
    participant STT as GeminiAudioSTT / Whisper
    participant Brain as Gemini LLM (7-Key)
    participant TTS as Edge-TTS Cloud
    participant Bus as Background EventBus

    User->>Flutter: Speaks ("Take me to Golconda Fort")
    Note over Flutter: VAD detects speech onset<br/>Buffers 16kHz PCM audio
    User->>Flutter: Stops speaking (Silence > 650ms)
    Note over Flutter: VAD fires end-of-turn
    Flutter->>WS: ws.send({"type":"audio_pcm16", "data":"<base64>", "turn_id":"TURN-001"})
    WS->>STT: transcribe(pcm_audio)
    STT-->>WS: "Take me to Golconda Fort"
    WS->>Flutter: ws.send({"type":"transcript", "text":"Take me to Golconda Fort"})

    critical Route / Intent Check
        WS->>WS: detect_navigation_intent() -> match!
        WS-->>Flutter: route_manager.start("Golconda Fort")
    end

    WS->>Brain: GeminiClient.stream("Take me to Golconda Fort")
    loop For each completed sentence
        Brain-->>WS: Yields sentence chunk
        WS->>Flutter: ws.send({"type":"sentence", "index":0, "text":"Setting route to Golconda Fort."})
    end
    Brain-->>WS: Stream done (full reply)
    WS->>Flutter: ws.send({"type":"done", "reply":"...", "emotion":"Talking", "turn_id":"TURN-001"})

    par TTS & Playback
        Flutter->>WS: GET /tts?text=Setting route to Golconda Fort.&turn_id=TURN-001
        WS->>TTS: Communicate(text, "en-GB-ThomasNeural")
        TTS-->>WS: MP3 audio bytes
        WS-->>Flutter: audio/mpeg HTTP 200
        Flutter->>User: Audio Playback (Speaker)
    and Memory Intelligence V2
        WS->>Bus: publish_conversation_finished(TURN-001, text, reply)
        Note over Bus: Background worker extracts<br/>routines, places, and updates graph
    end
```

---

## 4. Technical Audio Specifications

| Parameter | Current Specification | Source Code Reference | Flutter Mobile Target |
|---|---|---|---|
| **Audio Format** | Raw PCM Mono | `backend/assistant/config.py:81` | 16-bit Linear PCM Mono |
| **Sample Rate** | 16,000 Hz (16 kHz) | `config.STT_SAMPLE_RATE = 16000` | 16,000 Hz |
| **Bit Depth** | Float32 (web) / Int16 (desktop) | `backend/api/websocket.py:17`, `capture.py:16` | 16-bit Signed Integer (Int16 Little Endian) |
| **VAD Algorithm** | WebRTC VAD + RMS gate | `backend/assistant/audio/vad.py:20` | Client-side energy/zero-crossing or Silero VAD |
| **VAD Speech Onset** | RMS > 0.035 | `dashboard/components/VoiceController.tsx:12` | Configurable RMS threshold (~0.035) |
| **VAD Silence End** | 650 ms base (adaptive up to 2000 ms) | `VoiceController.tsx:19-22`, `config.py:123-125` | 650 ms silence timer |
| **Network Payload** | Base64-encoded string inside JSON | `websocket.py:17` (`{"data":"..."}`) | Base64 JSON or raw binary WebSocket frame |
| **TTS Codec** | MP3 (`audio/mpeg`) | `backend/api/fastapi_app.py:201` | Native MP3 decode via `audioplayers` |

---

## 5. Multilingual & Code-Switching Handling

One of Blueye's standout capabilities is code-switching (e.g., Telugu mixed with English: *"Tank Bund ki route entha time paduthundi?"*).

### Script & Language Detection Strategy
1. **Input Transcription (`cloud.py:87-98`):**
   The prompt explicitly instructs Gemini:
   > *"Transcribe this audio verbatim in its original language (English, Hindi, Telugu, or a mix). Output ONLY the transcript text."*
2. **Output Voice Selection (`backend/assistant/tts/engine.py:49-62`):**
   Script inspection determines the Edge-TTS voice without an extra LLM call:
   ```python
   def detect_voice(text: str) -> str:
       for ch in text:
           o = ord(ch)
           if o in range(0x0C00, 0x0C80):   # Telugu Unicode block
               return "te-IN-MohanNeural"
           if o in range(0x0B80, 0x0C00):   # Tamil Unicode block
               return "ta-IN-PallaviNeural"
           if o in range(0x0900, 0x0980):   # Devanagari (Hindi) Unicode block
               return "hi-IN-MadhurNeural"
       return "en-GB-ThomasNeural"          # Default British English / Romanised
   ```

---

## 6. Migration Division of Labor (Flutter vs. Python)

| Voice Pipeline Component | Current Host | Target Host (Flutter Architecture) | Rationale |
|---|---|---|---|
| **Microphone Capture** | Browser Web Audio API / PyAudio | **Flutter App (Android)** | Only the phone has physical access to user audio. |
| **Client VAD & Silence End** | Browser JS (`VoiceController.tsx`) | **Flutter App (Dart)** | Eliminates transmitting dead silence to the cloud. |
| **Audio Encoding (PCM)** | Browser Float32 -> Base64 | **Flutter App (Dart)** | Lightweight Int16/Float32 encoding. |
| **Speech-to-Text (STT)** | Python (`faster-whisper` / Gemini) | **Python Backend (Cloud)** | Heavy compute / Gemini API key security. |
| **Intent & Dispatching** | Python (`bridge.py`) | **Python Backend (Cloud)** | Centralized business logic. |
| **Gemini LLM Generation** | Python (`GeminiClient`) | **Python Backend (Cloud)** | Manages 7 API keys, RAG, and memory injection. |
| **Text-to-Speech (Edge-TTS)** | Python (`edge_tts`) | **Python Backend (Cloud)** | Generates MP3 stream centrally. |
| **Audio Playback** | Browser `<audio>` element | **Flutter App (Android)** | Plays MP3 over device speakers/headphones. |
| **Barge-in Interruption** | Browser Event / Python Bus | **Flutter App (Dart)** | Immediately halts local playback and signals `/ws/chat`. |
