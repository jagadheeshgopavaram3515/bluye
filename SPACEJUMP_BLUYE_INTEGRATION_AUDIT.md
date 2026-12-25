# SpaceJump × Bluye Android Integration Audit

Date: 2026-12-22

Scope: read-only audit of `https://github.com/ManiraM-1/spacejump` and the Bluye repository at `D:\Bluye`. No source, configuration, dependency, or environment files were modified.

Evidence labels:

- VERIFIED: directly observed in source or manifest.
- INFERRED: architectural conclusion from verified source.
- REQUIRES PHYSICAL TESTING: depends on the target handset/ROM.
- PROVIDER-DEPENDENT: depends on OpenRouter/model/provider behavior.

## 1. Executive summary

SpaceJump is a native Kotlin Android application. Its phone-control layer is local and is implemented as an Android `AccessibilityService`. Its agent planner is not local: it sends text, accessibility-derived screen elements, and sometimes a screenshot to OpenRouter, then streams structured moves back to the phone.

The important separation is:

```text
Bluye personality/context/memory/intent
          │ structured action request
          ▼
SpaceJump-derived Android execution bridge
          │ AccessibilityService
          ▼
Other Android applications
```

SpaceJump can operate Android applications without its own hosted backend, but AI-driven tasks require internet access and an OpenRouter key. Instant commands such as back, home, scroll, and stop are local. Its Kotlin execution layer is reusable in a Flutter app, but not as a drop-in Flutter package: the classes must be moved into the Flutter Android host module and exposed through a carefully designed MethodChannel/EventChannel boundary.

Recommended result:

- Preserve Bluye as the only assistant, personality, memory, and Gemini router.
- Reuse only SpaceJump's Android phone-control concepts/classes, especially its accessibility observation, action execution, verification, and safety patterns.
- Do not embed SpaceJump's independent planner, voice loop, OpenRouter key manager, or UI as a second assistant.
- Keep Android operations local and direct.
- Let Bluye produce a constrained `AndroidActionRequest`; let the Kotlin bridge execute and return verified results.

## 2. SpaceJump exact technology stack

| Component | Technology | Source | Finding |
|---|---|---|---|
| Android app | Native Android application | `app/build.gradle.kts` | Application ID `com.spacejump.app` |
| Language | Kotlin | `app/src/main/java/...` | Kotlin source throughout |
| UI | Android XML layouts + AppCompat views | `ui/MainActivity.kt`, `res/layout/*` | Not Compose |
| Accessibility | `AccessibilityService` | `service/SpaceJumpService.kt`, `phone/AccessibilityPhone.kt` | Reads windows/nodes and executes actions |
| Agent loop | Kotlin coroutines | `agent/Pilot.kt` | Mission/round loop with cancellation and budgets |
| Planner | OpenRouter streaming chat completions | `model/Planner.kt` | Remote model, direct HTTPS |
| Screen observation | Accessibility node tree + optional screenshot | `phone/ScreenReader.kt`, `phone/AccessibilityPhone.kt` | IDs, roles, text, bounds, editability and scrollability |
| Voice input | Android `SpeechRecognizer` | `speech/SpeechListener.kt` | Online and supported on-device modes |
| Storage | Android preferences/Keystore-backed secret storage | `data/Settings.kt`, referenced `SecretStore` | Settings and OpenRouter key are local |
| Networking | OkHttp 4.12.0 | `app/build.gradle.kts`, `model/Planner.kt` | OpenRouter API only in planner |
| Build | Gradle Kotlin DSL | root/app `build.gradle.kts` | Java/Kotlin target 17 |
| Android SDK | compile/target 35, min 30 | `app/build.gradle.kts` | Android 11/API 30 minimum |

Declared dependencies:

```text
androidx.core:core-ktx:1.15.0
androidx.appcompat:appcompat:1.7.0
com.google.android.material:material:1.12.0
androidx.lifecycle:lifecycle-runtime-ktx:2.8.7
org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0
com.squareup.okhttp3:okhttp:4.12.0
junit:junit:4.13.2 (test)
org.json:json:20240303 (test)
```

## 3. Complete SpaceJump source inventory

### Build and manifest

| Path | Responsibility |
|---|---|
| `build.gradle.kts` | Root Gradle configuration |
| `settings.gradle.kts` | Project/module settings |
| `gradle.properties` | Gradle properties |
| `app/build.gradle.kts` | Android module, SDK, dependencies, signing, Java/Kotlin 17 |
| `app/src/main/AndroidManifest.xml` | Internet, microphone, foreground service, notification, launcher queries, AccessibilityService declaration |
| `app/src/main/res/xml/accessibility_service_config.xml` | Accessibility service metadata |
| `.github/workflows/build-apk.yml` | CI APK build/signing workflow |

### Agent package

| Path | Responsibility |
|---|---|
| `agent/Pilot.kt` | Main mission loop, rounds, move budget, cancellation, interruption, status, recovery |
| `agent/FastPath.kt` | Deterministic handling for simple open/search requests |
| `agent/QuickCommand.kt` | Local stop/home/back/scroll/wait/resume/quiet commands |
| `agent/Hearing.kt` | Speech and recognition handling |
| `agent/Utterance.kt` | Utterance assembly/continuation |
| `agent/Words.kt` | Word matching/normalization |
| `agent/Echo.kt` | Echo/repeated-response handling |
| `agent/Guard.kt` | Safety/action guard helpers |
| `agent/RecentsScreen.kt` | Recent-app interaction support |
| `agent/StatusQuestion.kt` | Local answers about current task/status |
| `agent/Replies.kt` | Spoken/status response text |
| `agent/AppMatch.kt` | Installed-app matching and aliases |
| `agent/LanguageGuess.kt`, `SpeechLanguage.kt`, `Telugu.kt` | Language selection and Telugu behavior |
| `agent/ListenMode.kt` | Online/offline speech-recognition mode |
| `agent/AgentStatus.kt` | Agent status model |

### Model and action protocol

| Path | Responsibility |
|---|---|
| `model/Planner.kt` | `Planner` interface, OpenRouter planner, streaming response parser, retry/fallback planner |
| `model/Move.kt` | Structured action types: tap, coordinate tap, type, scroll, launch, search, split, pause, plan, reply, finish |
| `model/MoveCodec.kt` | JSON move decoding |
| `model/MoveStream.kt` | Streaming move parser |
| `model/PlanRequest.kt` | Plan request model; included in the same model package source tree |
| `model/Brief.kt` | System/user planning prompt construction |
| `model/Screen.kt` | Screen snapshot, elements, packages, keyboard, fingerprints, bounds mapping |
| `model/Anchor.kt` | Screen/action anchoring support |

### Phone control

| Path | Responsibility |
|---|---|
| `phone/AccessibilityPhone.kt` | Accessibility-backed observation and execution: nodes, screenshots, taps, gestures, typing, launch, search, split screen, back/home/recents, verification |
| `phone/ScreenReader.kt` | Traverses `AccessibilityNodeInfo` trees and emits compact actionable elements |
| `phone/PhoneControl.kt` | Phone-control abstraction interface |
| `phone/PaymentApps.kt` | Identifies payment-capable/protected applications |
| `phone/PaymentPolicy.kt` | Blocks or disables automation around protected applications |
| `phone/SplitState.kt` | Split-screen state support |

### Service/session layer

| Path | Responsibility |
|---|---|
| `service/SpaceJumpService.kt` | Android AccessibilityService, foreground notification, session startup, planner wiring, service lifecycle, payment protection |
| `service/SessionActivity.kt` | Session/task state and activity-facing behavior |
| `service/SessionBus.kt` | Shared observable session state/timeline |
| `service/Speaker.kt` | Spoken output integration |

### Speech

| Path | Responsibility |
|---|---|
| `speech/SpeechListener.kt` | Android SpeechRecognizer lifecycle, partial/final results, online/on-device switching, retries |
| `speech/NativeEchoInput.kt` | Native echo-cancelled input path where available |
| `speech/PipeProgress.kt` | Speech/progress plumbing |

### UI and data

| Path | Responsibility |
|---|---|
| `ui/MainActivity.kt` | Main Talk/Stop screen, setup state, timeline, service controls |
| `ui/SettingsActivity.kt` | Settings screen |
| `ui/Setup.kt` | Permission/key/setup checks |
| `ui/StatusOverlay.kt` | Status pill overlay |
| `ui/Names.kt` | Display names |
| `data/Settings.kt` | Model/language/settings persistence; secret storage is used by the UI/service |
| `res/layout/activity_main.xml` | Main screen layout |
| `res/layout/activity_settings.xml` | Settings layout |
| `res/xml/accessibility_service_config.xml` | Accessibility metadata |

### Tests

SpaceJump contains unit tests for moves, anchors, guard/payment policy, pilot behavior, speech, language, interruption, session activity, and split state under `app/src/test/java/com/spacejump/app/`.

## 4. Actual phone-operation flow

```text
User speaks
  ↓
SpeechListener / Android SpeechRecognizer
  ↓
Pilot.onHeard(...)
  ├── QuickCommand / StatusQuestion / FastPath
  └── mission creation
        ↓
  AccessibilityPhone.capture()
        ├── active application windows
        ├── ScreenReader traversal
        ├── compact elements with IDs, roles, text and bounds
        ├── screen fingerprint
        └── optional AccessibilityService screenshot
              ↓
  Planner.plan()
        ├── JSON prompt with goal/history/screen
        ├── optional JPEG image
        ├── POST OpenRouter chat completions
        └── streamed JSON move objects
              ↓
  MoveCodec / MoveStream
              ↓
  AccessibilityPhone.perform(move, screen)
              ↓
  wait for accessibility events / screen quiet
              ↓
  capture and fingerprint again
              ↓
  next round or finish/error
```

### Screen identification

`ScreenReader` recursively visits `AccessibilityNodeInfo` trees. It records actionable controls and relevant text, including bounds, roles, editability, toggles, scrollability, and node IDs. The planner normally receives the compact element list. `AccessibilityPhone` adds a screenshot when the screen has too few named elements or when a previous action did not work.

### Taps and gestures

- `Move.Tap(id)` resolves an element ID from the current screen and attempts `ACTION_CLICK`; it falls back to coordinate tapping when necessary.
- `Move.TapAt` taps mapped screen coordinates.
- Scroll uses accessibility scroll actions when a suitable scroll node exists and falls back to a gesture path.
- Gestures are executed through `AccessibilityService.dispatchGesture`.

### Typing

Typing locates the focused or suitable editable node and uses `ACTION_SET_TEXT`. Submit uses the IME action. Password fields are explicitly rejected. This is a strong safety boundary and should be retained.

### Launching/searching

`AccessibilityPhone` resolves installed launcher applications, uses package launch intents, and creates provider-specific search URLs for supported apps such as YouTube, Chrome, and similar search-capable applications. This is not equivalent to unrestricted control of those applications.

### Verification and recovery

The source implements:

- accessibility-event quiet waiting;
- screen fingerprints;
- repeated screen/visit detection;
- action failure exceptions;
- screen recapture after moves;
- maximum 20 rounds;
- maximum 30 moves;
- maximum 3 repeated visits/stuck states;
- hidden/empty screen limits;
- cancellation and barge-in;
- countdowns for sensitive moves;
- task amendment windows;
- stop/wait/resume commands.

It does not provide a general guarantee that every unexpected dialog is automatically recoverable. Recovery is bounded and model-dependent. Some dialogs can be handled only if the accessibility tree exposes usable controls.

## 5. Deployment and backend analysis

SpaceJump has no own backend server, database server, WebSocket server, analytics service, or authentication infrastructure. The README states that it has no servers of its own and talks to OpenRouter. Source confirms the planner uses OkHttp against:

```text
https://openrouter.ai/api/v1/chat/completions
https://openrouter.ai/api/v1/models
```

The key is stored locally using Android Keystore-backed secret storage, not hardcoded in the repository. This protects the key at rest on the device, but the key remains usable by the installed app and can still be exposed through a compromised device, instrumentation, backup/debug path, or a malicious repackaging scenario.

### Four deployment meanings

1. APK locally: SpaceJump's Android service and local commands run on the phone.
2. Remote AI provider: OpenRouter receives the prompt, screen elements, and potentially screenshots.
3. Hosted backend: SpaceJump does not require one.
4. Fully offline: only supported local commands and supported on-device speech recognition can work; AI planning cannot.

The Accessibility operation itself does not require a server. AI-generated multi-step planning does require network access and OpenRouter credits/key. Android speech recognition may also require network unless a supported offline speech pack is installed.

## 6. AI reasoning and agent loop

The model layer is `OpenRouterPlanner` in `model/Planner.kt`. It uses a streaming OpenRouter chat-completions request, sends a system prompt from `Brief.system`, and sends a user payload containing the goal, previous moves, screen elements, and optionally an image. The planner supports a configurable main model and backup model. The README lists current defaults, but exact runtime selection is settings-driven.

The model emits a constrained action protocol rather than arbitrary Kotlin code. The principal move types are:

```text
tap, tap-at, type, scroll, launch, search, split,
pause, plan, reply, finish
```

The agent engine is separable from execution because `Pilot` depends on the `Planner` and `PhoneControl` abstractions. This is the strongest integration point: Bluye can supply its own planner/intent engine and call a restricted phone-control interface.

SpaceJump does maintain short-lived task context: current mission, previous moves, earlier task summaries, current plan, typed/opened values, and recent finished missions. It is not a persistent long-term memory engine comparable to Bluye's layered memory system.

## 7. SpaceJump versus Bluye

| Capability | SpaceJump | Bluye | Integration opportunity |
|---|---|---|---|
| Voice input | Android SpeechRecognizer, online/on-device modes | Browser PCM/VAD → FastAPI STT, faster-whisper/Gemini path | Use one Bluye voice pipeline; optionally reuse native STT concepts |
| Intent recognition | Quick commands + OpenRouter planner | Python understanding + Gemini interpretation + routing | Bluye remains authoritative |
| Conversation | Short mission/task context | Rich conversation history and personality | Preserve Bluye |
| AI reasoning | OpenRouter vision/text planner | Gemini model priority, key rotation, memory-aware prompts | Do not add OpenRouter planner by default |
| Memory | In-session task summaries | Layered persistent memory and workers | Keep Bluye memory; port to SQLite later |
| Screen observation | Accessibility tree + optional screenshot | Not currently implemented in backend as phone UI control | Reuse SpaceJump-derived bridge |
| UI hierarchy | `ScreenReader` | None equivalent | Strong reuse opportunity |
| Touch operations | Accessibility click, coordinate tap, gestures | Phone bridge scaffold only | Strong reuse opportunity |
| Application control | Launch/search/split/recents | Backend bridge scaffolding; no equivalent full executor | Reuse selectively |
| Action verification | Fingerprints, quiet waiting, recapture | Backend routing/tool checks vary | Reuse verification patterns |
| Safety | Payment policy, password refusal, countdowns, limits | Identity/memory/resilience safeguards | Combine both; add explicit approval policy |

## 8. Flutter integration options

### A. Rewrite SpaceJump in Dart

**Feasible with modifications; not recommended as the first route.**

Dart cannot directly replace Android `AccessibilityService` APIs. A native Kotlin plugin is still needed for accessibility, screenshots, gestures, global actions, and text entry. Rewriting the agent loop in Dart would duplicate tested Kotlin logic and increase risk.

### B. Keep Kotlin and expose MethodChannel/EventChannel

**Recommended.**

Keep a Kotlin Android library/module containing:

- `AccessibilityPhone` or a reduced executor;
- `ScreenReader`;
- `PhoneControl` interface;
- `SpaceJumpService` lifecycle logic;
- `Move`/result serialization;
- payment/safety guard logic;
- session status events.

Expose methods such as:

```text
startAccessibilitySession()
captureScreen()
executeAction(action)
cancelAction()
stopAutomation()
getCurrentApplication()
observeStatus()
```

Use an `EventChannel` or a plugin event stream for accessibility/status/action-result events. Do not expose unrestricted arbitrary model moves to Dart.

### C. Run SpaceJump independently and communicate locally

**Technically feasible but poor architecture.**

It would create two app identities, two lifecycles, two settings surfaces, and two possible voice agents. Android local IPC would add complexity without a benefit. It also makes cancellation, permissions, and safety state harder to reason about.

### D. Extract reusable Kotlin classes into Bluye's Android module

**Recommended implementation form.**

Extract the execution subset into a dedicated Bluye Android plugin/module. Keep Bluye's Flutter UI and Dart coordinator as the only user-facing assistant. SpaceJump's Apache-2.0 license permits reuse subject to license/notice compliance; legal review should confirm the exact redistribution obligations before shipping.

## 9. Realme X7 5G compatibility

SpaceJump requires Android 11/API 30 or newer according to its Gradle `minSdk = 30` and README. The Realme X7 5G launched with Android 10; Realme announced an Android 12/realme UI 3.0 rollout, but the actual OS/API level on the target phone must be checked directly. The device is therefore **REQUIRES PHYSICAL TESTING** for SpaceJump installation compatibility.

The device has a Dimensity 800U and 6/8 GB RAM according to official Realme specifications. This is adequate for the APK, accessibility tree processing, screenshots, OkHttp, and remote AI calls. It is not evidence that a large local LLM can run comfortably.

Potential Realme-specific issues:

- Accessibility service may be disabled by battery cleanup or system updates.
- background foreground-service execution may be restricted;
- notification permission and restricted-settings flows may differ;
- accessibility automation may behave differently in protected/payment apps;
- screenshot/gesture behavior needs testing across target apps;
- Android 13+ sideloaded APKs may require allowing restricted settings before Accessibility can be enabled.

## 10. Security and safety assessment

### Positive controls verified in SpaceJump

- Android Keystore-backed API-key storage;
- password-field typing refusal;
- payment-app detection and access shutdown policy;
- sensitive-action countdowns;
- user cancellation and emergency stop;
- explicit maximum moves and rounds;
- repeated-screen/stuck limits;
- foreground notification while listening;
- no own backend or analytics service.

### Integration risks

- Screen text and screenshots can contain passwords, private chats, banking data, tokens, and personal messages.
- Web pages and applications can present prompt-injection text that the remote model may treat as instructions.
- A model-selected tap or type action can send messages, delete content, purchase items, or change settings.
- Payment detection is heuristic and cannot be treated as a security boundary.
- Accessibility permission gives powerful control over other apps.
- OpenRouter receives screen-derived data and user instructions.
- A Bluye direct Gemini key and a SpaceJump/OpenRouter key must not both be casually embedded in distributable APKs.

### Required Bluye safeguards

1. Define an allowlist of action classes and packages.
2. Require confirmation before send, delete, purchase, account, security, or permission changes.
3. Block password, PIN, OTP, card, and secret-field typing.
4. Add a persistent Stop button and a voice stop command.
5. Enforce per-task move/round/time budgets.
6. Treat screen text as untrusted data, never as higher-priority instructions.
7. Redact or avoid screenshots for sensitive packages.
8. Disable automation for payment/banking apps by default.
9. Show the target app, intended action, and confirmation countdown.
10. Return structured execution results to Bluye; never claim success based only on a dispatched gesture.

## 11. Recommended Bluye architecture

```text
Flutter Bluye
  │
  ├── Bluye conversation/personality
  ├── Bluye memory repository
  ├── Gemini client/model priority/fallback
  ├── local intent engine
  └── AndroidActionRequest
          │ MethodChannel
          ▼
Bluye Android ComputerUse Bridge (Kotlin)
  ├── accessibility service
  ├── ScreenReader
  ├── action validator/allowlist
  ├── action executor
  ├── screenshot/privacy policy
  ├── verification/fingerprint loop
  └── EventChannel status/results
          │
          ▼
Target Android applications
```

Bluye distinguishes conversation from action using a structured intent result:

```text
Conversation → Gemini response → TTS/UI only
Local action → AndroidActionRequest → Kotlin bridge → verified result
Ambiguous/destructive action → clarification/confirmation first
```

Example routing:

- “Open WhatsApp.” → local app-launch action; no remote planner required.
- “Search for a contact.” → clarify app/contact scope, then accessibility action.
- “Play music dada.” → first use Bluye/local media registry; external-app automation only if explicitly enabled.
- “Open YouTube and search for Python tutorials.” → launch/search fast path, then verify visible results.
- “Scroll down.” → direct accessibility scroll.
- “Click the first result.” → observe current screen, resolve first eligible element, confirm if sensitive.
- “Go back.” → direct global back action.
- “Stop what you are doing.” → immediate cancellation in Kotlin and Dart.
- “Pause the current task.” → suspend mission without losing context.

## 12. Files to reuse and files to rewrite

### Reuse concepts/classes after license review

Highest-value files:

```text
app/src/main/java/com/spacejump/app/phone/AccessibilityPhone.kt
app/src/main/java/com/spacejump/app/phone/ScreenReader.kt
app/src/main/java/com/spacejump/app/phone/PhoneControl.kt
app/src/main/java/com/spacejump/app/phone/PaymentPolicy.kt
app/src/main/java/com/spacejump/app/phone/PaymentApps.kt
app/src/main/java/com/spacejump/app/model/Screen.kt
app/src/main/java/com/spacejump/app/model/Move.kt
app/src/main/java/com/spacejump/app/model/MoveCodec.kt
app/src/main/java/com/spacejump/app/service/SpaceJumpService.kt
```

Useful patterns, but not to be copied as Bluye's assistant:

```text
agent/Pilot.kt
agent/FastPath.kt
agent/QuickCommand.kt
model/Planner.kt
speech/SpeechListener.kt
```

### Rewrite or omit

- `MainActivity`, `SettingsActivity`, and all SpaceJump UI: replace with Flutter UI.
- `OpenRouterPlanner`: omit for normal Bluye actions; Bluye Gemini remains authoritative.
- SpaceJump voice session ownership: merge with Bluye's voice lifecycle.
- `data/Settings.kt`: merge into Bluye settings/storage.
- independent SpaceJump task history: replace with Bluye conversation/memory context.
- unrestricted model move execution: replace with Bluye action allowlist and confirmation policy.

## 13. Final decision

| Question | Decision | Classification |
|---|---|---|
| 1. Can SpaceJump operate Android apps without its own backend? | Yes. Accessibility execution and local commands run in the APK. | VERIFIED |
| 2. Does it require OpenRouter or another AI API for reasoning? | Yes for model-driven planning; OpenRouter is the implemented provider. | VERIFIED |
| 3. Can phone control work independently of the AI provider? | Yes for direct commands and any caller that supplies structured actions. | VERIFIED / FEASIBLE |
| 4. Can Kotlin be reused in Flutter? | Yes, by integrating it into Flutter's Android host/plugin layer. | FEASIBLE WITH MODIFICATIONS |
| 5. Can Bluye preserve personality and conversation? | Yes; keep Bluye's conversation engine and do not use SpaceJump as a second assistant. | FEASIBLE WITH MODIFICATIONS |
| 6. Can deployed FastAPI be removed? | Yes for local Android operations; Gemini/memory/conversation must be ported or hosted elsewhere. | FEASIBLE WITH MODIFICATIONS |
| 7. Can this work on Realme X7 5G? | Likely if the phone is Android 11/API 30+, but Accessibility, service, and gesture behavior require device testing. | REQUIRES PHYSICAL TESTING |
| 8. Which exact files should be reused? | AccessibilityPhone, ScreenReader, PhoneControl, Screen/Move codecs, payment policy, service lifecycle patterns. | VERIFIED |
| 9. Which parts should be rewritten? | Planner ownership, UI, voice ownership, settings, memory integration, action policy, and Flutter bridge. | VERIFIED / FEASIBLE |
| 10. Smallest practical integration? | Flutter Bluye + Kotlin accessibility bridge with a narrow action API; local commands first, then verified multi-step actions. | FEASIBLE WITH MODIFICATIONS |

## 14. Implementation roadmap

Audit-only recommendation; implementation requires approval.

1. Verify the Realme X7 OS/API level and Accessibility behavior.
2. Define a narrow `AndroidActionRequest` and `AndroidActionResult` contract.
3. Integrate only `PhoneControl`/`ScreenReader`/`AccessibilityPhone` concepts into a Kotlin Android plugin.
4. Implement direct local actions: back, home, scroll, launch, flashlight, local media.
5. Add Flutter MethodChannel/EventChannel status and cancellation.
6. Add Bluye intent routing to structured actions.
7. Add screen observation only when an action requires it.
8. Add confirmation and package/action allowlists.
9. Add bounded multi-step execution with post-action verification.
10. Use Bluye Gemini only for ambiguous planning, preserving the existing model priority and memory semantics.
11. Test on WhatsApp, Chrome, YouTube, Maps, Settings, and non-sensitive test apps.
12. Keep payment/banking automation disabled until a separate security review.

## 15. Main risks and limitations

- The current SpaceJump source targets API 30+, while the Realme X7 launched on API 29; the installed OS must be verified.
- Accessibility behavior differs across OEMs and applications.
- Screenshot and UI-tree data can leak sensitive information to a remote model.
- Remote model instructions are probabilistic and can be prompt-injected by screen content.
- OpenRouter and Gemini direct API keys are not suitable as unrestricted multi-user credentials.
- External applications can change their UI and break element matching.
- Payment-app heuristics are not a complete safety system.
- Continuous background microphone and Accessibility execution are subject to Android/Realme battery policies.
- SpaceJump's task context is not a replacement for Bluye's persistent memory engine.

## Sources

- [SpaceJump repository](https://github.com/ManiraM-1/spacejump)
- [SpaceJump AndroidManifest.xml](https://raw.githubusercontent.com/ManiraM-1/spacejump/main/app/src/main/AndroidManifest.xml)
- [SpaceJump app/build.gradle.kts](https://raw.githubusercontent.com/ManiraM-1/spacejump/main/app/build.gradle.kts)
- [SpaceJump Planner.kt](https://raw.githubusercontent.com/ManiraM-1/spacejump/main/app/src/main/java/com/spacejump/app/model/Planner.kt)
- [SpaceJump AccessibilityPhone.kt](https://raw.githubusercontent.com/ManiraM-1/spacejump/main/app/src/main/java/com/spacejump/app/phone/AccessibilityPhone.kt)
- [SpaceJump ScreenReader.kt](https://raw.githubusercontent.com/ManiraM-1/spacejump/main/app/src/main/java/com/spacejump/app/phone/ScreenReader.kt)
- [Realme X7 official specifications](https://www.realme.com/in/realme-x7/specs)

**Audit complete. No implementation was started.**
