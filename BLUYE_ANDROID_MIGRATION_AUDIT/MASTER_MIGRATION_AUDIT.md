# Bluye standalone Android migration audit

Audit date: 2026-12-25. Scope: D:/Bluye source and dependency inspection, current upstream SpaceJump execution sources and primary platform documentation. Only reports in this directory were written. No source/config/dependency changes, deployment, package installation, device commands, permissions or APK installation were performed.

Evidence labels: VERIFIED = directly inspected source or primary documentation; INFERRED = architecture derived from those facts; REQUIRES TESTING = build/device/provider evidence needed; UNKNOWN = not established. This is a migration design audit, not proof that every repository file was exhaustively reviewed or every existing feature works. No full test suite was run during this audit-only phase. Earlier test results are historical, not new APK verification.

## Recommendation

Target Option B: Flutter presentation, a faithful Dart port of Bluye conversation/state/prompt/memory/routing semantics, and Kotlin native audio/OS/accessibility services. Keep Option C (narrow embedded Python) as a measured contingency for difficult parity components. Do not ship the complete desktop Python requirements or a second SpaceJump planner by default. No mandatory FastAPI deployment or laptop is required by this design; Gemini and several existing services still need internet. Implementation remains unapproved.

## Existing architecture and evidence map

| Area | Source and symbol | Finding | Confidence |
|---|---|---|---|
| Presentation | dashboard/app/page.tsx:Page; components/BluyeAvatar.tsx | Landscape cluster, media avatar and navigation; turn-aware reactions | VERIFIED |
| Browser voice | components/VoiceController.tsx | Audio capture/VAD, /ws/chat, reaction/TTS coordination | VERIFIED |
| HTTP host | backend/api/fastapi_app.py:create_app | HTTP/WS registration, watchdog/route/reminder/event startup | VERIFIED |
| API runtime | backend/api/runtime.py:get_gemini_client/get_audio_stt | Process singleton clients and beast state | VERIFIED |
| AI persona | backend/assistant/llm/gemini.py:SYSTEM_PROMPT/_build_prompt | Character, identity, language, history, memory and time | VERIFIED |
| Gemini routing | llm/gemini_keys.py; gemini_registry.py; config.py | Error/quota-aware key/model selection and registry | VERIFIED source; live credentials UNKNOWN |
| Understanding | understanding/engine.py; llm/interpretation.py; emotion/controller.py | Local interpretation -> reconciled metadata -> deliberate reaction | VERIFIED |
| Memory | memory/engine.py:MemoryEngine; canonical_worker.py; events/bootstrap.py | Layered direct writes plus canonical event path | VERIFIED; integration defects documented |
| Realtime | realtime/query.py; manager.py:RealTimeManager; providers.py | Deterministic plus Gemini intent fallback and external search | VERIFIED |
| Navigation | navigation/route_manager.py; route_engine.py; map_matcher.py | GPS, place resolution/clarification, ORS route/snap | VERIFIED |
| Tools | tools/registry.py:build_default_registry; router.py:try_tools | 13 desktop tools, deterministic/model selection | VERIFIED; not all exposed on WS entry point |
| Phone prototype | BluyeMobile/services/phoneCommands.js, phoneBridge.js | Expo companion is a remote execution/GPS client | VERIFIED |
| Android execution source | upstream phone/AccessibilityPhone.kt, ScreenReader.kt, PhoneControl.kt | Reusable concepts with guard/model dependencies | VERIFIED upstream; integration REQUIRES TESTING |

## Frontend feature continuity

Active routes: / cluster, /map full map, /vad-test audio diagnostics, /reaction-test media diagnostics. Preserve startup/greeting, idle/listening/thinking, three rotating Talking clips, laugh/anger/hunger, sad/curious, goodbye and beast transitions. Preserve status/speedometer/telemetry, captions, music panel, map follow/heading/ETA/maneuvers, candidate selection, route cancel, GPS diagnostics, microphone permission/unlock and degraded states. Full component matrix is in FRONTEND_FEATURE_INVENTORY.md, including inactive cards, alternate avatar and interviewer artifacts.

Visual contract: Rajdhani font, #05080f base, #3bc9ff cyan, #eaf4ff foreground, translucent cyan-edged panels, vignette, video background, glow/pulse and animated visibility. Flutter should recreate these rather than redesign them. Portrait adaptation is new design work; landscape fixed-stage behavior is the current baseline.

## Character and intelligence preservation

Preserve SYSTEM_PROMPT bytes as a versioned asset with config substitutions, not a newly written equivalent. Include frontend pickup greeting, deterministic beast/phone replies, serious/deep-mode behavior, response guard, guest privacy, language matching and voice styles. Default configured assistant name is Bluey; migration must not silently rename its spoken identity. English default voice is en-GB-ThomasNeural, Hindi hi-IN-MadhurNeural, Telugu te-IN-MohanNeural; private overrides UNKNOWN.

Default model order matches requested four-model order. _model_priority may prepend an explicit model and excludes retired models. Copy model-first/key/quota/retry/stream semantics, not just REST URL calls. Registry presence does not prove reachability on the selected API version. No provider probes or API keys used in this audit. Public APK keys are extractable: prefer owner provisioning for a private installation; public production requires an attested/gated credential architecture.

## Memory and voice

Memory retains working/profile/project/episodic/emotional/relationship/semantic layers plus canonical history, graph, routines and places. Migrate into transactional SQLite while preserving IDs, timestamps, active/history semantics, text and vector backend metadata; keep original export for rollback. Core memory needs no FastAPI, but lifecycle initialization currently lives in server startup. Current canonical indexing bridge and routine/place config defects must be characterized/repaired separately before defining parity.

Cloud Gemini STT, Edge online TTS and desktop Whisper/audio paths differ. Browser audio_pcm16 frames are decoded as float32; protocol naming must not mislead a port. Preserve VAD/echo/noise/stale-turn guards and cancellation. Native audio capture/playback replaces browser primitives; Android SpeechRecognizer is optional, not an automatic voice replacement. Edge voice adapter and on-device model feasibility require APK/device proof. See voice report for tested-versus-proposed distinctions.

## Dependency and runtime decisions

FastAPI -> runtime/Gemini/memory/realtime/navigation/events; desktop core -> commands/tools/audio; Expo -> remote HTTP/WS and limited phone adapters. NumPy, CTranslate2/faster-whisper, sounddevice/PortAudio, pygame, Playwright/browser, native AEC and optional torch prevent assuming requirements portability. Python itself can embed on Android; the whole dependency graph is not verified. Local FastAPI is possible in principle but adds a server lifetime, sockets and packaged dependencies without solving native APIs. In-process Dart services and Kotlin channels are the preferred end state.

## Feature migration matrix

| Capability | Decision | Destination | Risk |
|---|---|---|---|
| Persona/prompt/context | PRESERVE semantics / PORT representation | Dart assets/services | Behavioral drift |
| Gemini keys/models/quota | PORT | Dart provider router | Shared project quotas, leaked keys |
| Understanding/reactions/guards | PORT | Pure Dart policy | Vocabulary/threshold/order drift |
| Avatar/reaction media | PRESERVE assets / PORT playback | Flutter media | Decoder pressure, completion races |
| Voice/STT/TTS | ADAPT platform I/O | Kotlin capture, Dart provider adapter | Voice identity/Edge transport |
| Memory/history/graph/routines | PORT persistence and lifecycle | SQLite/local workers | Existing defects/import/recall |
| Realtime search | PRESERVE providers / PORT client/rules | Dart | Existing validation gaps, network |
| Navigation/GPS/places | PORT/ADAPT | Dart navigation + Kotlin GPS | ORS/tiles online; OEM lifecycle |
| Reminder/speech queues | ADAPT | Active session + durable scheduling | Doze, exact time and audio focus |
| Tool registry/routing | PRESERVE concept / PORT | Dart typed registry | Desktop/WS capability mismatch |
| Desktop app/file/browser handlers | REPLACE incompatible mechanism | Kotlin intents/SAF/HTTP | Restricted equivalents, no force-stop |
| Phone battery/contacts/volume | PORT/ADAPT | Kotlin APIs | Permission/provider variability |
| Calls/media | ADAPT; missing handlers are new work | Telecom/MediaSession | Roles and app restrictions |
| Accessibility automation | ADAPT selected upstream concepts | Kotlin service | Licensing, protected UI, injection |
| Companion settings/logs/diagnostics | PORT | Flutter | Do not lose existing QA tools |
| Legacy interview/unused components | ADAPT pending product decision | Optional module/archive | Reachability UNKNOWN; no silent removal |
| Mandatory HTTP/WS transport | REPLACE locally after parity | Streams/channels | Preserve event ownership |

No feature is approved for REMOVE. Desktop unrestricted process/path behavior has restricted Android equivalents and cannot be promised unchanged.

## Android execution and safety

Use native direct APIs for intents, audio/volume, location, contacts and media. Accessibility handles node observation, gestures and back/home/recents when enabled. No unrestricted OS control: Wi-Fi toggling, in-call operations, protected screens and scoped storage impose limits. Confirm sends/deletes/purchases/account changes/irreversible tasks; never type passwords/PINs/OTPs/payment data. Kotlin validates actions, stale-screen references and scope independently of Gemini. Keep a persistent offline Stop.

SpaceJump minSdk30 fits API31, but code reuse is not a drop-in module. Current AGPL-3.0 licensing requires review before copying; retain no OpenRouter planner. Flutter communicates via typed Pigeon/MethodChannel requests and EventChannel observations/status. Preserve action/turn IDs and cancellation ownership.

## Deployment, performance and decision answers

1. Flutter can reproduce observed web capabilities, but parity is REQUIRES TESTING, not automatic conversion.
2. Preserve exact prompt/guards/context/voice/assets and compare behavioral fixtures.
3. Gemini registry/key semantics can be ported; mobile credential safety remains a design constraint.
4. Memory semantics/data can be retained; unchanged Python engine is conditional on packaging proof and current repairs.
5. STT/TTS services can be adapted; exact voice transport/native performance UNKNOWN.
6. Local Python/FastAPI is technically plausible, full dependency support UNKNOWN.
7. Port browser media/state, Gemini orchestration/rules/repositories to Dart and OS/capture/services to Kotlin in Option B.
8. Mandatory deployed FastAPI can be eliminated in the recommended design.
9. SpaceJump execution concepts/components can be considered after license/dependency review.
10. Flutter/Kotlin use typed channels; no second network brain.
11. Native APIs first, guarded accessibility for UI actions.
12. Android12 supports scoped actions, not arbitrary system authority; see OS matrix.
13. Laptop-free after installation is the release acceptance target, not yet demonstrated.
14. Local controls, packaged media, stored memory/GPS fixes can work offline.
15. Gemini reasoning/cloud STT, Edge synthesis, search/routing/uncached maps need internet.
16. Comfortable operation on 6GB Realme is UNKNOWN until PSS/thermal/battery/decoder profiling.
17. Smallest practical sequence is parity baseline -> device/voice proof -> Gemini+memory -> voice/avatar -> navigation/tools -> guarded accessibility -> standalone acceptance.
18. Most at risk: precise voice identity, canonical recall, continuous background mic/reminders, desktop file/process/browser behavior, simultaneous video performance, navigation offline expectations and private key exposure.

## Report index and execution gates

Read FRONTEND_FEATURE_INVENTORY.md; BLUYE_PERSONALITY_PRESERVATION.md; BLUYE_GEMINI_MIGRATION_AUDIT.md; BLUYE_MEMORY_MIGRATION_AUDIT.md; BLUYE_VOICE_MIGRATION_AUDIT.md; BLUYE_FASTAPI_DEPENDENCY_AUDIT.md; BLUYE_TOOL_MIGRATION_MATRIX.md; BLUYE_ANDROID_OS_CONTROL_AUDIT.md; BLUYE_FLUTTER_KOTLIN_ARCHITECTURE.md; BLUYE_DEPLOYMENT_AUDIT.md; BLUYE_SECURITY_AUDIT.md; BLUYE_IMPLEMENTATION_ROADMAP.md.

Primary external evidence: [Flutter channels](https://docs.flutter.dev/platform-integration/platform-channels), [Chaquopy packaging](https://chaquo.com/chaquopy/doc/current/android.html), [Android Accessibility API](https://developer.android.com/reference/android/accessibilityservice/AccessibilityService), [Android12 changes](https://developer.android.com/about/versions/12/behavior-changes-12), [SpaceJump PhoneControl](https://github.com/ManiraM-1/spacejump/blob/main/app/src/main/java/com/spacejump/app/phone/PhoneControl.kt), [SpaceJump license](https://github.com/ManiraM-1/spacejump/blob/main/LICENSE), [Google API-key security](https://docs.cloud.google.com/gemini/platform/models/start/api-keys).

Remaining evidence gaps: exact private env overrides, exhaustive reachability of legacy features, pinned upstream revision, Android native wheels, Edge service parity, current model reachability, physical device permissions/background survival, packaged asset footprint, licensing/distribution review and end-to-end data migration. Resolve with explicit implementation approval and separately scoped experiments. Audit ends here; no implementation started.
