# Flutter/Kotlin architecture
Recommendation INFERRED: target Option B, Flutter UI + Dart Bluye services + Kotlin OS/audio/accessibility execution. This ports existing behavior; it does not invent a second assistant. Stage migration and compare Python outputs before retirement. Option C is a contingency if a narrow Python package proof reduces parity risk.

| Option | Compatibility | Performance/memory | Effort/maintenance | Reliability/security |
|---|---|---|---|---|
| A Flutter + whole embedded Python/FastAPI | Desktop audio, Playwright and ML wheels unresolved | Interpreter/server/native libraries overhead; UNKNOWN measured | Few apparent ports but large packaging burden | Android cannot guarantee daemon survival; loopback surface |
| B Flutter + Dart logic + Kotlin | Explicit ports of pure rules/state; native APIs fit phone | Smallest likely runtime; media dominates | Higher initial parity work, one mobile architecture | Durable DB and native lifecycle easier to own |
| C Flutter + selective Python | Pure modules more plausible than full backend | Extra interpreter but excludes desktop ML/audio | Two runtimes and compatibility bridge | Viable only after dependency/build spike |

VERIFIED dependency blockers in requirements: sounddevice/PortAudio, pygame, Playwright/browser, faster-whisper/CTranslate2, optional torch, native AEC/lxml/NumPy. Compatibility of each Android wheel/ABI remains UNKNOWN, not categorically impossible. [Chaquopy docs](https://chaquo.com/chaquopy/doc/current/android.html) support embedded Python/arm64 and require appropriate packages; this does not make the full requirements file portable.

Proposed ownership: Flutter widgets/video/captions/maps/settings; Dart TurnCoordinator, Gemini router, prompt/context builder, understanding/reconciliation/reaction policy, typed ToolRegistry, navigation/realtime adapters and SQLite repositories; Kotlin user-started voice foreground session, AudioRecord/audio focus, permissions, Telecom/media/location, Accessibility execution and persistent stop.

Use Pigeon typed bindings or MethodChannel for commands and EventChannel for state. Keep actionId, turnId, cancellation token, schema version, status and verified postcondition; validate action arguments natively. Flutter emits action requests; Kotlin rejects unauthorized actions regardless of model instructions. Avoid raw accessibility node handles crossing boundaries. Cloud screen data minimized/redacted before Gemini.

Separate conversation turn lifecycle from automation task lifecycle; cancellation terminates both related work and pending media. One owner determines reaction/TTS playback. Use DB transactions for durable writes and resumable jobs. No local WS required in final target; transitional adapter may preserve legacy contracts for regression fixtures.

Exact service scheduling, binary size, CPU, RAM, thermal and battery REQUIRES TESTING on Realme. No APK or plugin was built in this audit. [Flutter channel docs](https://docs.flutter.dev/platform-integration/platform-channels).

