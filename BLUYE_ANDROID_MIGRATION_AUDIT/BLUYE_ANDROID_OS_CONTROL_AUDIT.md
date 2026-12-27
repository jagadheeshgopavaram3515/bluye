# Android OS control audit
Source evidence: BluyeMobile/services/phoneCommands.js, android/{call,media,volume,contacts,battery}.js, backend/api/phone_bridge.py, existing SpaceJump audit and current upstream Kotlin sources. No Flutter pubspec/MethodChannel implementation was established by repository inventory. No connected phone was modified.
| Capability | Android API/implementation | Permission | Local/cloud | Limitations |
|---|---|---|---|---|
| Open apps | PackageManager/intents | package visibility declarations | Local | resolve installed launcher |
| Back/home/recents | Accessibility global actions | user-enabled Accessibility | Local | screen/OEM restrictions |
| Tap/swipe/scroll | node actions/dispatchGesture | Accessibility | Local | stale nodes and custom UI |
| Read screen | AccessibilityNodeInfo | Accessibility | Local | incomplete trees, redact secrets |
| Screenshot | Accessibility takeScreenshot API30+ | service capability | Local | protected windows fail |
| Dial | ACTION_DIAL | usually no CALL_PHONE | Local | current prototype opens dialer only |
| Place call | Telecom/ACTION_CALL | CALL_PHONE/role constraints | Local | confirm recipient/action |
| Answer/reject/end | Telecom/InCallService/role | dialer role and API-specific authority | Local | not universal; prototype unavailable |
| Music transport | MediaSession controllers/intents | notification access/session authority as needed | Local | player-specific; prototype placeholders |
| Volume | AudioManager | stream/policy dependent | Local | DND/ringer restrictions |
| Flashlight | CameraManager | camera availability/permission handling | Local | camera contention |
| Notifications | NotificationListenerService | special user grant | Local | redact content/OTP |
| Location | Android/Fused location | foreground/background location as used | Local sensor | permissions/OEM limits |
| Bluetooth | Bluetooth APIs | CONNECT/SCAN as needed API31 | Local | consent; newer target restrictions differ |
| Wi-Fi | settings panel/suggestions | relevant network/location grants | Local | no ordinary unrestricted toggle |
| Contacts | Contacts Provider | READ_CONTACTS | Local | minimize data access |
| Files | SAF/content resolver | user URI grants | Local | scoped access |
| Reminders | alarms/notifications/WorkManager | exact alarm if justified; OS-version notification grant | Local | Doze and exact scheduling differ |
| Stop | notification + in-app stop + service cancellation | service-owned UI | Local | must work without Gemini/network |

SpaceJump current source VERIFIED: PhoneControl has capture/perform/fingerprint/waitQuiet; AccessibilityPhone depends on PaymentPolicy, Guard, AppMatch, Move/Screen/Element models and cancellation callbacks; ScreenReader maps nodes/bounds and suppresses password field value. Guardrails must cover OTP/payment too, not just isPassword. Build minSdk30 fits user-provided API31; target/compile35 differs from minimum.

Reuse selected execution concepts or components, not OpenRouter Planner/Pilot personality/voice. Pin an upstream revision before implementation. Current LICENSE is AGPL-3.0; copying requires licensing review and compliance design. Independent implementation of concepts is a separate engineering/legal decision.

[AccessibilityService API](https://developer.android.com/reference/android/accessibilityservice/AccessibilityService), [Android12 behavior](https://developer.android.com/about/versions/12/behavior-changes-12), [SpaceJump source](https://github.com/ManiraM-1/spacejump), [license](https://github.com/ManiraM-1/spacejump/blob/main/LICENSE). API availability VERIFIED documentation; Realme behavior REQUIRES TESTING.

