# Risks & Unknown Factors

1. **Free-Tier Quota Shifts:** Google AI Studio free-tier RPM/RPD limits are dynamic; heavy 4h/day voice usage could hit `429` if concentrated in bursty minutes (mitigated by Bluye's 7-key rotation).
2. **Edge-TTS Upstream Changes:** Relies on Microsoft's public endpoint (`edge-tts>=7.4.2`).
3. **Security Gap:** Public deployment without Bearer token auth + HTTPS/WSS would expose your Gemini keys' quota and personal memory.
4. **1 GB RAM Risk:** Running `t4g.micro` (1 GB) leaves little headroom if `sentence-transformers` or `faster-whisper` is enabled; `t4g.small` (2 GB) is strongly recommended.
