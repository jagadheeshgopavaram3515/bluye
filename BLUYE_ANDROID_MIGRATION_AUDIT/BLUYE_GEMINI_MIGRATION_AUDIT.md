# Gemini migration audit
VERIFIED files: backend/assistant/llm/gemini.py (GeminiClient), gemini_keys.py (GeminiDispatchLimiter, error_details, classify_error and client proxy), gemini_registry.py (registry), assistant/config.py.

Default GEMINI_MODEL_PRIORITY is gemini-flash-lite-latest, gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemini-2.5-flash-lite. _model_priority can prepend an explicitly selected model and filters retired registry entries. Defaults are verified; effective private environment overrides and current provider availability are UNKNOWN in this audit. No key values were inspected. Config supports numbered keys, maximum attempts and fallback limits; a seven-slot capability does not prove seven independent quota projects.

Preserve model-first routing, project/quota dimensions, retry delays, cooldown state, unsupported-model handling, invalid-key handling, dispatch limits, request deduplication and partial-stream semantics. Never restart a delivered stream on another model and duplicate spoken output. Preserve workload routing for STT, consolidation and auxiliary calls, not only main chat.

stream_with_interpretation buffers a structured generation with reply and metadata; stream offers chunked legacy generation. The frontend consumes done and then synthesizes speech. A Dart SSE adapter can deliver internal tokens while preserving final metadata and turn IDs; it must not silently change latency/behavior by speaking unguarded tokens.

Direct Flutter HTTPS calls are technically feasible (INFERRED). Port _build_prompt, _model_priority, structured parsing/reconciliation, speaker gates, history updates and all proxy routing semantics; package availability is not equivalent to behavior parity. A selective Python runtime could preserve these source algorithms only after its SDK dependency closure is proven on Android (REQUIRES TESTING).

Personal single-user APK: provision owner-supplied keys after install; encrypt at rest with Android Keystore-backed keys, exclude backups/logs, set quotas and revocation controls. Keystore cannot make an API key secret while the app uses it. Do not distribute seven unrestricted production keys. Public distribution needs an attested/authenticated managed gateway or backend credential mediation; this changes operational infrastructure and needs a separate decision. No mandatory FastAPI server does not imply securely concealable shared cloud credentials.

Sources: [Google API key guidance](https://docs.cloud.google.com/gemini/platform/models/start/api-keys), [Flutter native channels](https://docs.flutter.dev/platform-integration/platform-channels). Device SDK/stream compatibility and current model endpoints REQUIRES TESTING.

