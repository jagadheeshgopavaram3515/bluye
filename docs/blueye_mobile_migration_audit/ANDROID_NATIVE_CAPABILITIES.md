# Android Native Capabilities & Security Audit

**Document ID:** `AUDIT-AND-008`  
**Date:** November 2026  
**Auditor:** Android Integration Specialist & Play Store Policy Reviewer  
**Scope:** In-depth evaluation of Android OS restrictions, permissions, foreground services, background execution limits, and Google Play Store compliance.

---

## 1. Native Capability Inventory & Android OS Restrictions

Modern Android (Android 10 through Android 15, API level 29-35) enforces aggressive battery optimization, background execution limits, and strict permission gating.

| Capability | Flutter Package / Native API | Required Permissions | Foreground Service Required? | Play Store Policy Risk |
|---|---|---|---|---|
| **Microphone (Foreground)** | `record` package / `AudioRecord` | `android.permission.RECORD_AUDIO` | No (when app is open) | Low (Standard runtime permission) |
| **Microphone (Background)** | Android `ForegroundService` | `RECORD_AUDIO`, `FOREGROUND_SERVICE_MICROPHONE` | **YES (Strict Mandatory)** | **HIGH:** Google Play restricts background mic access. Requires justification. |
| **GPS (Foreground)** | `geolocator` | `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION` | No (when in view) | Low |
| **GPS (Background Tracking)** | `geolocator` + `flutter_background_service` | `ACCESS_BACKGROUND_LOCATION`, `FOREGROUND_SERVICE_LOCATION` | **YES (Mandatory)** | **MEDIUM:** Requires explicit in-app prompt and privacy disclosure. |
| **Battery Information** | `battery_plus` | None (BroadcastReceiver `ACTION_BATTERY_CHANGED`) | No | Zero risk |
| **Volume Adjustment** | `volume_controller` / `AudioManager` | `android.permission.MODIFY_AUDIO_SETTINGS` | No | Zero risk |
| **Contacts Lookup** | `flutter_contacts` / `ContactsContract` | `android.permission.READ_CONTACTS` | No | **MEDIUM:** Sensitive data permission; must declare purpose. |
| **Phone Dialing (Open Dialer)** | `url_launcher` (`tel:...`) | None (Uses Android Intent `ACTION_DIAL`) | No | **Zero risk (Recommended)** |
| **Direct Auto-Dialing** | Custom MethodChannel (`ACTION_CALL`) | `android.permission.CALL_PHONE` | No | **HIGH:** Google Play strictly restricts `CALL_PHONE` unless default dialer. |
| **Incoming Call Detection** | `PhoneStateListener` / `TelephonyCallback` | `android.permission.READ_PHONE_STATE` | Yes (if detecting while closed) | **HIGH:** Restricted permission group. |
| **In-Call Answering / Ending** | Android `TelecomManager` | `ANSWER_PHONE_CALLS`, `MANAGE_OWN_CALLS` | Yes | **CRITICAL:** Play Store bans third-party call answering unless default assistant/dialer. |
| **Music Play / Pause / Skip** | `MediaSessionManager` / Notification Listener | `BIND_NOTIFICATION_LISTENER_SERVICE` | Yes | **HIGH:** Special access settings screen required. |

---

## 2. Deep Dive: Background Microphone & Audio Recording

### The Hard Android Constraint
Since Android 9 (Pie) and reinforced in Android 11-14:
- **Background apps CANNOT access the microphone.** If an app attempts to read from `AudioRecord` without an active foreground service, Android silently feeds **zeroes (pure silence)** to the buffer.
- On Android 14+ (API 34), a foreground service accessing the microphone **MUST** declare `android:foregroundServiceType="microphone"` in `AndroidManifest.xml`.
- Furthermore, Google Play Developer policies explicitly audit apps using `FOREGROUND_SERVICE_MICROPHONE`.

### Architectural Recommendation for Blueye
1. **Riding Mode (Screen-On / Mounted Phone):**  
   Keep the phone display awake (`wakelock_plus`). When the app is on screen, microphone capture operates with zero OS restrictions and snappy sub-second responsiveness.
2. **Screen-Off / Background Mode:**  
   Launch an active Android Foreground Service with a persistent notification (e.g., *"Blueye Co-Pilot is listening for your command"*).
3. **Alternative Architecture (Push-to-Talk or Bluetooth Button):**  
   Support headset media button clicks (Bluetooth intercom / helmet headset button double-tap) to wake the app into active recording.

---

## 3. Deep Dive: Background GPS & Telemetry

### The Requirement
During bike navigation, the rider often turns the screen off to save battery, or places the phone in a pocket/tank bag while receiving audio directions.

### The Solution: Android Foreground Service with Location Type
```xml
<!-- AndroidManifest.xml -->
<uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />
<uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION" />
<uses-permission android:name="android.permission.ACCESS_BACKGROUND_LOCATION" />
<uses-permission android:name="android.permission.FOREGROUND_SERVICE" />
<uses-permission android:name="android.permission.FOREGROUND_SERVICE_LOCATION" />

<service
    android:name="com.blueye.assistant.LocationService"
    android:foregroundServiceType="location"
    android:exported="false" />
```

- When navigation is activated, Flutter spawns the foreground service showing a notification: *"Blueye Navigation Active — Routing to Golconda Fort (ETA 4:15 PM)"*.
- The background service streams coordinates over `/ws/mobile` every 2 to 5 seconds.
- Battery impact is negligible (~3-5% per hour with modern GPS fused location providers).

---

## 4. Deep Dive: Dialing vs. Auto-Calling

### Dialing Approaches
1. **Approach A: System Dialer Handoff (`ACTION_DIAL` via `tel:<number>`) — RECOMMENDED**
   - Opens the phone's native dialer with the contact's number pre-entered.
   - User taps the green dial button on screen or helmet headset.
   - **Zero permissions required.**
   - **100% compliant with Google Play Store policies.**
2. **Approach B: Direct Auto-Dial (`ACTION_CALL` + `CALL_PHONE`)**
   - Dials immediately without opening the dialer UI.
   - Requires `CALL_PHONE` permission.
   - Google Play will reject the app unless submitted with a detailed permissions declaration video demonstrating why hands-free motorcycle operation necessitates direct calling.
   - *Recommendation:* Start with Approach A for personal testing and Play Store launch. Add Approach B only if an internal sideloaded APK is needed.

---

## 5. Network Switching & WebSocket Resilience

Mobile devices constantly transition between Wi-Fi and 4G/5G mobile data, passing through dead zones.

### Mobile Reconnection State Machine
```
[WebSocket Connected] ─── Network Drop ──► [WebSocket Disconnected]
                                                    │
                                                    ▼
                                           [Exponential Backoff]
                                           (1s -> 2s -> 4s -> 8s)
                                                    │
                                                    ▼
                                           [Ping Server /health]
                                                    │
                        ┌───────────────────────────┴───────────────────────────┐
                        ▼                                                       ▼
                 [Server Online]                                         [Network Dead]
                        │                                                       │
                        ▼                                                       ▼
           [Re-establish /ws/chat]                                    [Wait for Connectivity]
           [Re-establish /ws/mobile]                                  (via connectivity_plus)
           [Flush Cached GPS Frame]
```

- The Flutter client must use `connectivity_plus` to listen for cellular/Wi-Fi handover.
- In-flight GPS frames are queued locally: only the single latest fix is transmitted on reconnect (`pendingGps`), preventing socket buffer flooding.
