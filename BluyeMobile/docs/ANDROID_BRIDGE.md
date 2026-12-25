# Bluye ↔ Android Companion Bridge (V2)

The Raspberry Pi is the brain. The phone is a **bridge**: it receives lightweight
JSON commands from Bluye over the **existing `/ws/mobile` socket** and executes
Android APIs. No AI, memory, or navigation logic lives on the phone.

## Command protocol (already implemented, both sides)

Same socket the GPS bridge already uses — now bidirectional.

```
Pi  → phone : { "type":"command", "cmd_id":"c7", "action":"battery.status" }
phone → Pi  : { "type":"command_result", "cmd_id":"c7", "status":"success", "battery":64, "charging":true }

phone → Pi  : { "type":"phone_event", "event":"incoming_call", "name":"John" }   // Bluye then speaks "John is calling."
```

`status` is always one of: `success` | `permission_denied` | `not_available` |
`not_connected` | `timeout` | `error`. Failures never crash the app; Bluye speaks
a graceful line for each.

### Actions

| Action | Module | Params |
|---|---|---|
| `battery.status` | `android/battery.js` | — |
| `music.volume_up` / `music.volume_down` | `android/volume.js` | — |
| `music.play/pause/resume/stop/next/previous` | `android/media.js` | — |
| `call.dial` | `android/call.js` | `target` (name or number) |
| `call.answer` / `call.reject` / `call.end` | `android/call.js` | — |
| `contacts.search` | `android/contacts.js` | `query` |

Routing lives in `services/phoneCommands.js`; the socket wiring is in
`services/realtime.js` (`handleCommand` / `sendRaw`) + `hooks/useLocationTracking.js`.

## ⚠️ This requires a custom dev build (leaves Expo Go)

Every one of these features needs native Android code. **Expo Go can no longer run
the app once these modules are wired.** One-time setup:

```bash
cd BluyeMobile
# 1. install SDK-correct versions (this overrides the guessed versions in package.json)
npx expo install expo-battery expo-contacts
npm install react-native-volume-manager
# 2. generate native projects
npx expo prebuild
# 3. build + run a dev client on the device
npx expo run:android          # or: eas build --profile development
```

## Feature status

| Feature | Status | Notes |
|---|---|---|
| **Battery** (level/charging/power-save) | ✅ works after dev build | `expo-battery`, no permission |
| **Contacts** search + number | ✅ works after dev build | `expo-contacts`, `READ_CONTACTS` |
| **Outgoing call** ("call Mom") | ✅ works after dev build | resolves contact → opens dialer via `Linking('tel:')` |
| **Volume up/down** | 🟡 needs native lib linked | `react-native-volume-manager` + `MODIFY_AUDIO_SETTINGS` |
| **Media transport** (play/pause/next of Spotify) | 🔴 needs custom native module | see below — currently returns `not_available` |
| **Call accept/reject/end** | 🔴 needs custom native module | Android Telecom restrictions; returns `not_available` |
| **Notification reading** | 🔴 needs custom native service | `NotificationListenerService`; disabled |

## Native modules still to build (the 🔴 three)

These have **no drop-in library** and need hand-written Kotlin in an Expo local
module (`npx create-expo-module --local`) or the `android/` project after prebuild:

1. **MediaModule** — use `MediaSessionManager.getActiveSessions()` (requires the
   app to hold Notification Listener access) → `MediaController.getTransportControls()`
   for play/pause/skip. Wire into `services/android/media.js`.
2. **CallModule** — `TelecomManager` (`ANSWER_PHONE_CALLS`, `endCall()` API 28+) +
   a `PhoneStateListener`/`BroadcastReceiver` that pushes `phone_event`
   `incoming_call` frames. Wire into `services/android/call.js`.
3. **NotificationModule** — a `NotificationListenerService` + the user-granted
   "Notification access" setting; forward only `IMPORTANT_PACKAGES`
   (`services/android/notifications.js`) as `phone_event`s.

The Pi side already understands all of these actions and speaks their results, so
finishing a native module is purely on-device Android work — the protocol won't
change.
