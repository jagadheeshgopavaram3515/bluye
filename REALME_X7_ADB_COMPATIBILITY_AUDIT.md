# Realme X7 5G ADB Compatibility Audit

Date: 2026-12-22  
Mode: read-only ADB inspection

No applications, permissions, settings, battery policies, Accessibility services, or source files were modified. No personal app data was inspected.

## Executive result

The authorized device is a realme RMX3092 running Android 12/API 31. It satisfies SpaceJump's declared `minSdk = 30`. It is suitable in principle for Flutter, Kotlin, AccessibilityService, direct Gemini HTTPS, and local persistence. Runtime automation was not exercised because that would require installing/enabling a service; those items remain physical tests.

## 1. ADB connection

ADB: `C:\Users\Jagadheesh\AppData\Local\Android\Sdk\platform-tools\adb.exe`

Observed:

```text
<serial redacted> device product:RMX3092 model:RMX3092 device:RMX3092L1 transport_id:1
device
```

One device was connected and authorized. The serial is redacted.

## 2. Actual device identity

| Property | ADB value |
|---|---|
| Manufacturer | `realme` |
| Model | `RMX3092` |
| Device | `RMX3092L1` |
| Product | `RMX3092` |
| Android | `12` |
| API | `31` |
| Security patch | `2024-03-05` |
| Build | `RMX3092_11_F.14` |
| ROM property | `V12.1` |
| CPU ABI | `arm64-v8a` |
| ABI list | `arm64-v8a,armeabi-v7a,armeabi` |
| Hardware/platform | `mt6853` |
| Verified boot | `green` |
| Low-RAM property | Empty/not reported |

SpaceJump requires API 30; this phone has API 31. **Minimum SDK compatibility: VERIFIED.** It is not evidence of compatibility with newer API 33/34-specific behavior.

## 3. RAM and CPU

ADB evidence:

```text
MemTotal:     5653340 kB
MemFree:       168736 kB
MemAvailable: 1787036 kB
SwapTotal:    3145724 kB
SwapFree:      621968 kB
nproc: 8
CPU architecture: 8
Hardware: MT6853V/TNZA
```

Interpretation:

- Physical RAM reported by the kernel is approximately 5.65 GiB, consistent with a 6 GB device variant.
- Approximately 1.71 GiB was available at inspection time.
- Approximately 3 GiB swap is not physical RAM and is not counted as device RAM.
- No low-RAM flag was reported.
- No benchmark or sustained thermal test was performed.

Flutter, Kotlin, Accessibility tree traversal, occasional screenshots, Gemini requests, SQLite, and Android TTS/STT are reasonable workloads. A local LLM is outside Bluye's design and is not recommended.

## 4. Storage

```text
/data/user/0       109G total, 67G used, 42G available, 62% used
/storage/emulated  109G total, 67G used, 42G available, 62% used
```

There is ample space for an APK, SQLite memory, logs, and optional speech assets. No personal files were scanned. `ro.crypto.state` was not successfully captured in this run and remains UNKNOWN.

## 5. Accessibility state

```text
settings get secure accessibility_enabled          → null
settings get secure enabled_accessibility_services → null
```

No Accessibility Service is currently enabled, which is compliant with the audit rules. Android 12 supports the APIs used by SpaceJump: `AccessibilityService`, `AccessibilityNodeInfo`, windows/events, `ACTION_CLICK`, `ACTION_SET_TEXT` where permitted, global actions, `dispatchGesture()`, and the relevant Accessibility screenshot path.

This does not prove every application exposes usable nodes or accepts every action. After APK installation the user must manually enable Bluye's Accessibility Service in Android Settings.

## 6. Screen and gesture compatibility

| Capability | API result | Runtime status |
|---|---|---|
| Accessibility nodes/windows/events | Supported by API 31 | Not exercised |
| `ACTION_CLICK` | Supported | Not exercised |
| `ACTION_SET_TEXT` | Supported where target permits | Not exercised |
| Back/home/recents global actions | Supported through service | Not exercised |
| `dispatchGesture()` | Supported | Not exercised |
| Accessibility screenshot | API-compatible | Not exercised |
| Coordinate mapping | API-compatible | Display-bound test required |
| Keyboard/input-method observation | API-compatible | Target-keyboard test required |

SpaceJump's `ScreenReader`, `AccessibilityPhone`, node IDs, element bounds, fingerprints, gesture execution, and post-action recapture are therefore **API-compatible but REQUIRES PHYSICAL TESTING**.

## 7. Background and power state

Observed at audit time:

```text
deviceidle: mState=ACTIVE, mLightState=ACTIVE
power: mWakefulness=Awake
power: mIsPowered=true
power: mPlugType=2
power: mBatteryLevel=22
power: mDeviceIdleMode=false
stay_on_while_plugged_in=0
```

The phone was awake, powered, at 22% battery, and not in Doze during inspection. These are point-in-time observations. They do not prove long-term service reliability. Realme/Oplus background management may stop or defer services. Bluye should use a visible foreground service for active voice/automation sessions and must test lock-screen, idle, and prolonged-use behavior.

## 8. Permissions and SDK comparison

SpaceJump's audited manifest includes `INTERNET`, `ACCESS_NETWORK_STATE`, `RECORD_AUDIO`, `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_MICROPHONE`, `POST_NOTIFICATIONS`, and an AccessibilityService declaration.

For Bluye:

- Accessibility must be manually enabled.
- Gemini needs Internet and a credential strategy.
- Voice needs `RECORD_AUDIO`.
- Active background voice needs a visible foreground-service notification.
- App launching may require package visibility/intent handling.
- Screenshot behavior must be tested through the AccessibilityService.
- Media and flashlight permissions depend on the selected implementation.
- Overlay permission is not required for the core Accessibility bridge.

SpaceJump uses compile/target SDK 35 and min SDK 30. The API 31 device is within its supported minimum. Java/Kotlin 17 is primarily a build-toolchain requirement, not a claim about a phone-installed JDK.

## 9. SpaceJump compatibility matrix

| Feature | Compatibility | Evidence | Additional testing |
|---|---|---|---|
| AccessibilityService | API-compatible | Android 12/API 31 | Install and manually enable |
| ScreenReader | API-compatible | Accessibility APIs available | Test ordinary and WebView screens |
| UI identification | Conditional | Depends on app node tree | Test Chrome, YouTube, Settings, WhatsApp |
| Tap execution | API-compatible | Click/gesture APIs | Test visible/nested controls |
| Coordinate gestures | API-compatible | `dispatchGesture` supported | Test density/orientation |
| Typing | Conditional | `ACTION_SET_TEXT` availability | Test ordinary fields; preserve password refusal |
| Scrolling | API-compatible | Scroll actions/gestures | Test RecyclerView/WebView/custom screens |
| App launching | API-compatible | Android intents/package manager | Test installed packages |
| Screenshots | API-compatible | Accessibility screenshot path | Test callback in APK |
| Background operation | Conditional | Idle was active only now | Long foreground-session test |
| Foreground service | API-compatible | API 31 supports declared type | Test notification/start behavior |
| Flutter MethodChannel | Feasible | Standard Flutter Android host | Requires implementation/test |

## 10. Bluye performance assessment

| Workload | Assessment |
|---|---|
| Flutter UI | Suitable |
| Kotlin bridge | Suitable |
| ScreenReader | Suitable for ordinary trees; large WebViews may spike CPU |
| Occasional screenshots | Feasible; compression causes short spikes |
| Gemini HTTPS | Feasible; network-latency dependent |
| SQLite memory | Suitable |
| Android STT/TTS | Feasible; recognizer/language-pack dependent |
| Long visual automation | Feasible only with bounded loops and thermal testing |
| Continuous hidden microphone | Not recommended; policy/battery restricted |

Likely bottlenecks are network latency, Realme background policy, large accessibility trees, screenshot encoding, speech availability, battery, and thermal behavior—not basic Flutter/Kotlin execution.

## 11. Standalone APK and network behavior

A self-contained Bluye APK can operate without the laptop after installation if its UI, Kotlin bridge, persistence, and local actions are bundled and the user manually grants normal runtime access.

| Capability | Internet required |
|---|---:|
| Back/home/scroll/local app launch | No |
| Accessibility observation | No |
| Local music and SQLite | No |
| Gemini reasoning | Yes |
| OpenRouter-style visual planning | Yes |
| Online speech recognition | Usually yes |
| On-device speech recognition | No, if a compatible pack/service exists |

Gemini can reason directly from the APK without a deployed FastAPI server, but direct APK credentials remain a security risk.

## 12. Limitations and required physical tests

- No APK was installed.
- Accessibility was not enabled.
- No screenshot, gesture, tap, typing, scroll, launch, or target-app operation was performed.
- No sustained CPU, memory, thermal, battery, or latency test was performed.
- Realme background restrictions remain unmeasured.
- `ro.crypto.state` remains unknown.
- The 2024-03-05 security patch is an observed device state and should be considered in security review.

Required next tests: install a non-production APK, manually enable Accessibility, run back/home/scroll/tap/type/cancel on a test app, verify screenshots and results, test lock/idle/background behavior, and measure Gemini latency on Wi-Fi/mobile data.

## 13. Final decisions

| Decision | Result |
|---|---|
| A. Integrate SpaceJump Kotlin layer on this phone? | **FEASIBLE WITH MODIFICATIONS** — API/ABI compatible; runtime bridge testing remains |
| B. Installed Android satisfies API 30? | **VERIFIED** — API 31 |
| C. Bluye operate without laptop after APK install? | **FEASIBLE WITH MODIFICATIONS** |
| D. Local phone operations without Internet? | **FEASIBLE** — subject to Accessibility enablement and runtime test |
| E. Gemini without deployed FastAPI? | **FEASIBLE** — direct HTTPS; credential security required |
| F. Device-specific restrictions? | **REQUIRES PHYSICAL TESTING** — Realme background policy, service persistence, screenshots, gestures, speech |
| G. Smallest implementation plan? | Flutter + Kotlin Accessibility bridge + allowlisted local actions + SQLite + direct Gemini client |

Recommended first bridge:

```text
Flutter → MethodChannel → Kotlin AccessibilityService
       → launch / back / scroll / tap-test / cancel
       ← structured result + status events
```

Keep Bluye's Gemini priority, personality, conversation, and memory as the only assistant logic. Add screenshots and multi-step planning only after local actions, cancellation, verification, and Realme background behavior pass on a non-sensitive test application.

**ADB audit complete. No implementation was started.**
