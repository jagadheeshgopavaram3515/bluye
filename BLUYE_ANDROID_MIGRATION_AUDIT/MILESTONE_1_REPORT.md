# Bluye Android Migration — Milestone 1 Completion Report

**Status:** Milestone 1 Complete (Flutter Android Project + Kotlin GPS/Keystore Bridges + Embedded Dark OSM/ORS Map + Dart Navigation Core + Debug APK Installed on Realme X7)  
**Date:** 2026-12-25  

---

## 1. Frozen Baseline & Existing Files Preserved

- **Git tag created:** `pre-android-migration-baseline` (at `HEAD` `3141bab67a65b50b6db8867f719888ebcc486005`)
- **Git bundle backup:** `d:\Bluye\pre_android_migration_backup.bundle` (verified with `git bundle verify` — `okay`)
- **Existing directories untouched:** `backend/`, `dashboard/`, `BluyeMobile/`, `docker/`, `tests/` remain completely intact.
- **No AGPL-3.0 code copied:** SpaceJump was excluded.

## 2. Flutter Android Project Created

- **Root:** `d:\Bluye\bluye_android`
- **Package ID:** `com.bluye.bluye_android`
- **SDK / Toolchain:** Flutter `3.50.4` (`stable`) / Dart `3.14.4` installed at `D:\flutter`; Android `minSdk = 26`, `targetSdk = 34`, `compileSdk = 36` (`Build-Tools 36.0.0`, `Platform 36`).
- **Dependencies (`pubspec.yaml`):** `flutter_map: ^8.4.0`, `latlong2: ^0.10.1`, `http: ^1.7.0`, `sqflite: ^2.4.8`, `path: ^1.9.1`, `material_ui: ^1.1.0`.
- **Backup exclusion:** `android:allowBackup="false"` and `android:fullBackupContent="false"` configured in `AndroidManifest.xml`.

## 3. Native Kotlin Bridges

Implemented under `d:\Bluye\bluye_android\android\app\src\main\kotlin\com\bluye\bluye_android\`:

- `LocationBridge.kt`:
  - `MethodChannel("bluye/location")`: `getStatus`, `requestPermission`, `getCurrentLocation`, `startUpdates`, `stopUpdates`, `openLocationSettings`, `openAppSettings`.
  - `EventChannel("bluye/location_stream")`: typed live GPS fixes (`latitude`, `longitude`, `accuracy`, `speed`, `heading`, `altitude`, `provider`, `timestampMs`, `connected`, `status`, `error`) using Android `LocationManager` (`FUSED_PROVIDER` on API 31+, `GPS_PROVIDER`, `NETWORK_PROVIDER`).
- `CredentialStore.kt`:
  - `MethodChannel("bluye/credentials")`: AES-256-GCM encryption via `AndroidKeyStore` (`bluye_credential_master_key_v1`) backed by private `SharedPreferences` (`setSecret`, `getSecret`, `hasSecret`, `deleteSecret`, `listConfiguredKeys`). No API keys are bundled in the APK or committed to Git.
- `MainActivity.kt`: Wires `LocationBridge` and `CredentialStore` into `FlutterEngine` and forwards `onRequestPermissionsResult` + `onDestroy`.

## 4. Dart Navigation, Geocoding & ORS Port

Implemented under `d:\Bluye\bluye_android\lib\`:

- `config/navigation_config.dart`: Exact thresholds from `backend/assistant/config.py` and `LiveMap.tsx` (`offRouteThresholdM = 55`, `rerouteThresholdM = 90`, `rerouteCooldownS = 12`, `arrivalRadiusM = 35`, `gpsWeakAccuracyThresholdM = 35`, `mapMatchEnabledDefault = false`, `placeSearchRadiiKm = [5, 10, 25]`).
- `models/navigation_models.dart`: Typed `LocationFix`, `GeocodedPlace`, `PlaceCandidate`, `ClarificationOption`, `ClarificationState`, `PersonalPlace`, `RouteStep`, `NavRoute`, `NavigationSnapshot`.
- `services/navigation_math.dart`: Haversine, cumulative distances, polyline segment deviation (`snapProgress`), `fmtDistance`, `fmtDuration`, `fmtClock`.
- `services/nominatim_geocoder.dart`: Alias resolution (`golconda`, `charminar`, `hussain sagar`, `tank bund`, `hitech city`, `rgia`/`airport`), reverse location context (`1000m` cache), expanding bounded viewbox search (`5/10/25 km`), category/name/distance/city/importance/history ranking, proximity guard (`25/150 km`), clarification candidates, and best-effort geocoder fallback.
- `services/ors_client.dart`: `driving-car/geojson` Directions (`steps`, `way_points`) with structured failure reasons (`missingApiKey`, `unauthorized`, `rateLimited`, `noRoute`, `timeout`, `networkError`) + opt-in `snapToRoad` (`50m` cap).
- `services/personal_places_store.dart`: SQLite (`bluye_navigation.db`) storage for `home`, `office`, `gym`, `favourite_cafe` slots + destination visit history.
- `services/navigation_service.dart`: Single authoritative `ChangeNotifier` owning GPS state, follow/explore camera mode, monotonic `_routeSeq` cancellation (`latest wins`), clarification choice, off-route auto-rerouting, arrival detection, and voice announcement hook (`onAnnouncement`).

## 5. Embedded Map & Dark Bluye UI

Implemented under `d:\Bluye\bluye_android\lib\ui\`:

- `bluye_theme.dart`: `#05080F` base, `#07111F` map base, `#3BC9FF`/`#1FD3FF` cyan accents, translucent HUD panels, and dark inversion `ColorFilter` on OpenStreetMap raster tiles.
- `bluye_map_view.dart`: Embedded `FlutterMap` with dark-filtered OSM tiles, completed (`#667085`) + halo (`#051321`) + remaining (`#1FD3FF`) or off-route dashed (`#FFB020`) polylines, rotating rider heading marker + accuracy ring, destination pin, automatic camera follow + manual drag exploration + `Recenter` & zoom buttons.
- `navigation_hud.dart` & `bluye_cockpit_screen.dart`: Responsive Landscape & Portrait layouts, GPS status pill (`GPS LIVE`, `GPS WEAK`, `WAITING FOR GPS FIX`, `GPS DISABLED` + `Enable`, `GPS PERMISSION DENIED` + `Grant` / `Settings`), destination search bar, Personal Places quick chips + save dialog, `ClarificationCard`, `ActiveRouteHudCard`, and owner Settings sheet for post-install ORS API key entry into Android Keystore.

## 6. Verification Results

- **`flutter analyze`:** `No issues found!`
- **`flutter test -r expanded`:** **10/10 passed** (`8` unit/service tests in `test/navigation_logic_test.dart`, `2` responsive UI/state widget tests in `test/cockpit_widget_test.dart`).
- **`flutter build apk --debug`:** Succeeded (`d:\Bluye\bluye_android\build\app\outputs\flutter-apk\app-debug.apk`, `162,737,789` bytes).
- **Real device deploy (`RMX3092` / `VKSGYL65HE5PX4VW`):** Installed cleanly via `adb install -r` (`Success`) and launched `com.bluye.bluye_android/.MainActivity` (PID `13361`).

## 7. Security & Provisioning Notes

- No ORS or Gemini API keys are hardcoded in Dart/Kotlin or bundled in the APK.
- Open the Settings icon in the top-right of the Bluye search card on your phone to store your OpenRouteService API key securely inside Android Keystore.

## 8. Milestone 2 Scope (Pending Approval)

- Autonomous Gemini model discovery + 7-key sticky failover in Dart
- Edge TTS + Google STT + continuous voice pipeline + wake/stop
- Avatar video/audio playback overlay
- SQLite Memory Intelligence V2 + background consolidation
- Android phone controls & Accessibility action execution
