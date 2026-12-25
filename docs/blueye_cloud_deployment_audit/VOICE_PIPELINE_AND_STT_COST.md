# Voice Pipeline & STT Cost Audit

- **Audio Capture:** Client-side (Next.js `VoiceController.tsx` or future Flutter `record` package) captures **16 kHz mono PCM** with client-side VAD (`RMS > 0.035`, `650 ms` silence gap). **Silence is NOT sent** to the server.
- **STT (`backend/assistant/stt/cloud.py`):** `GeminiAudioSTT` encodes speech segments to WAV and calls `generate_content` with `HYBRID_STT_MODEL` + `GEMINI_REGISTRY` fallback (`gemini-3.5-flash-lite` / `gemini-3.1-flash-lite` / `gemini-2.5-flash`). `google-cloud-speech` is **not used** (**$0.00** Google Cloud STT cost).
- **TTS (`backend/api/fastapi_app.py:100-112`):** `edge_tts.Communicate(text, voice).stream()` synthesizes MP3 in memory (**$0.00** cost).
- **Gemini API Cost (1 Personal User):**
  - Free-tier quotas on Google AI Studio cost **$0.00/mo** (no credit card required, subject to dynamic RPM/RPD limits).
  - *Note:* Jio Google AI Pro consumer subscriptions do **not** include Gemini Developer API or Google Cloud credits.
