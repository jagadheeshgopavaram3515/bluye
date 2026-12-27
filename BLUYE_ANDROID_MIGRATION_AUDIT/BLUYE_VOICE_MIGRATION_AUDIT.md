# Voice migration audit
VERIFIED sources: dashboard/components/VoiceController.tsx, BluyeAvatar.tsx, backend/api/websocket.py, fastapi_app.py:_synth_mp3, assistant/stt/cloud.py:GeminiAudioSTT, stt/recognizer.py, audio/{capture,vad,aec}.py, tts/engine.py:EdgeStreamingTTS/detect_voice/style_for, core/pipeline.py.

Browser path: Web Audio captures mono samples; RMS VAD starts .035, stops .018, base silence 650ms up to 2000ms, minimum 320ms, peak gate .08, echo cooldown 350ms. Protocol name audio_pcm16 is misleading: backend decoding reads float32 samples and resamples to 16kHz. Preserve actual wire representation in transitional clients; target in-process format must explicitly specify sample type.

Cloud STT wraps audio as WAV and uses Gemini with bounded fallback; transcription success after a primary 429 is possible. API runtime uses cloud STT directly, while desktop recognizer has faster-whisper/hybrid behavior. Do not claim desktop Whisper automatically covers failed websocket cloud input. Noise and self-echo filters, stale-turn checks and cancellation must be retained.

Web TTS _synth_mp3 uses Edge voice detection and collects MP3 bytes. Desktop EdgeStreamingTTS additionally uses language/emotion style and sounddevice/miniaudio or pygame playback. These paths are not identical. Config defaults include hi-IN-MadhurNeural and te-IN-MohanNeural; preserve configured English voice too, not an assumed name. Optional local Piper/model assets are not proof of an Android runtime.

Flutter: Kotlin AudioRecord + audio focus/capture routing, Dart turn/VAD coordination, native/media playback and completion events. Retain reaction video plus separate audio before appropriate TTS, suppression of Talking, cancellation, underrun/error recovery and turn ownership. Browser user-gesture unlock becomes explicit Android microphone permission/start-session UI.

Android SpeechRecognizer is an optional fallback, not automatic replacement; language availability/offline engine and continuous listening vary. An on-device engine requires Android-compatible native binaries, model storage, acoustic benchmarks and thermal tests. faster-whisper/CTranslate2 desktop wheels cannot simply be pip-installed into APK. No device latency/RAM measured.

Edge-TTS is an online service accessed by a Python library, not Android's native TTS. Keeping exact voice needs a tested compatible adapter or selective Python package; continuity and service availability are UNKNOWN. Android TTS can supply offline voices only when installed; substitution changes identity and needs approval. Background mic needs user-started foreground session and Android restrictions/OEM tests. Desktop barge-in/AEC tests do not prove mobile echo cancellation.

Acceptance: Telugu/Hindi/code-switch recordings, silence/noise, same-turn reaction/TTS ordering, incoming calls/audio focus, Bluetooth/headphones, stop during each stage, screen-off, process recreation and network loss. [Android 12 changes](https://developer.android.com/about/versions/12/behavior-changes-12).

