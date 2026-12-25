# Next.js to Flutter Mobile Migration Blueprint

**Document ID:** `AUDIT-MIG-007`  
**Date:** November 2026  
**Auditor:** Flutter Architect & Frontend Specialist  
**Scope:** Complete inventory of the Next.js web kiosk UI and technical blueprint for replacing it with a production Flutter Android application.

---

## 1. Next.js Component Inventory

The existing frontend lives in `dashboard/` (Next.js 14 / React 18 / Tailwind CSS / Leaflet).

| Next.js Component | Source Path | Function in Web App | Mobile Relevance |
|---|---|---|---|
| **`Page`** | `dashboard/app/page.tsx` | Main kiosk dashboard layout (Gauges + Map + Avatar + Music) | Rebuild as Flutter `HomeScreen` with responsive bottom navigation. |
| **`BluyeAvatar`** | `dashboard/components/BluyeAvatar.tsx` | Dual HTML5 `<video>` elements cross-fading loop clips based on emotion | Rebuild with Flutter `video_player` or Rive interactive animation. |
| **`VoiceController`**| `dashboard/components/VoiceController.tsx` | Web Audio API mic capture, client VAD, WS `/ws/chat`, audio playback | Rebuild in Dart with `record` + `just_audio` + streaming WebSocket. |
| **`Speedometer`** | `dashboard/components/Speedometer.tsx` | SVG radial speedometer and tachometer | Rebuild as custom Flutter `CustomPainter` gauge. |
| **`LiveMap`** | `dashboard/components/navigation/LiveMap.tsx` | Leaflet map with OpenStreetMap tiles, polyline, GPS marker | Rebuild using `flutter_map` (OpenStreetMap) or Mapbox Flutter. |
| **`NavigationPanel`**| `dashboard/components/NavigationPanel.tsx` | Turn-by-turn banner, next road name, ETA, distance | Rebuild as Flutter navigation card overlay. |
| **`NavigationClarify`**| `dashboard/components/NavigationClarify.tsx` | Clarification dialog when destination is ambiguous | Rebuild as Flutter Modal BottomSheet. |
| **`MusicPanel`** | `dashboard/components/MusicPanel.tsx` | Song title, artist, playback controls | Rebuild as Flutter media control widget. |
| **`BatteryCard`** | `dashboard/components/BatteryCard.tsx` | Vehicle battery voltage gauge | Rebuild as Flutter metric card. |
| **`FuelCard`** | `dashboard/components/FuelCard.tsx` | Vehicle fuel percentage gauge | Rebuild as Flutter metric card. |
| **`StatusBar`** | `dashboard/components/StatusBar.tsx` | Top header with time, backend connectivity, mode | Rebuild as Flutter `AppBar` with status icons. |
| **`bluyeApi.ts`** | `dashboard/services/bluyeApi.ts` | TypeScript types, REST polling, WebSocket state manager | Re-implement in Dart as strongly typed repository services. |

---

## 2. Feature Migration Matrix

| Existing Next.js Feature | Flutter Target Equivalent | Backend Reuse | Migration Complexity |
|---|---|---|---|
| **Voice Interaction (Mic/Spk)** | `record` package + `just_audio` + WebSocket client | 100% (reuses `/ws/chat` protocol) | Medium |
| **Client VAD & Silence End** | Dart RMS energy calculator & silence timer | 100% | Low |
| **Dragon Companion Display** | `video_player` with cached MP4s or Rive | 100% (reuses emotion strings) | Low |
| **Turn-by-turn Navigation Map** | `flutter_map` + `latlong2` with OSM tiles | 100% (reuses `/api/navigation/route`) | Medium |
| **Live Phone GPS Streaming** | `geolocator` + `flutter_background_service` | 100% (reuses `/ws/mobile` frames) | Medium |
| **Destination Clarification** | `showModalBottomSheet` | 100% (reuses `/api/navigation/clarification`) | Low |
| **Vehicle Telemetry (Speed/RPM)** | `CustomPainter` radial gauge or `geekyants_flutter_gauges` | 100% (reuses `/ws/dashboard`) | Low |
| **Saved Personal Places UI** | Flutter Settings list with Google/OSM autocomplete | 100% (reuses `/api/navigation/places`) | Low |
| **Routine & Memory Viewer** | Flutter ListView with memory cards | 100% (reads canonical memories) | Low |
| **Android Phone Bridge** | Flutter `MethodChannel` (`battery_plus`, `flutter_contacts`, `url_launcher`) | 100% (reuses `/ws/mobile` commands) | Medium |

---

## 3. Recommended Flutter Architecture

```
lib/
├── main.dart                          # App entry point, Service initialization
├── core/
│   ├── constants/                     # API URLs, WebSocket endpoints
│   ├── network/
│   │   ├── api_client.dart            # Dio HTTP client (REST)
│   │   └── ws_client.dart             # WebSocket manager (reconnect & heartbeat)
│   ├── audio/
│   │   ├── audio_recorder_service.dart# 16kHz PCM capture via 'record'
│   │   ├── audio_player_service.dart  # Streaming MP3 playback via 'just_audio'
│   │   └── vad_processor.dart         # Client-side RMS speech detection
│   └── theme/                         # Dragon dark theme (cyan, amber, dark-slate)
├── features/
│   ├── voice/
│   │   ├── controllers/voice_controller.dart # Turn state machine (idle/listening/speaking)
│   │   └── presentation/voice_orb_widget.dart
│   ├── avatar/
│   │   └── presentation/dragon_avatar_widget.dart # Looping video player
│   ├── navigation/
│   │   ├── controllers/navigation_controller.dart
│   │   ├── presentation/map_screen.dart       # flutter_map view
│   │   └── presentation/turn_guidance_card.dart
│   ├── telemetry/
│   │   └── presentation/speedometer_gauge.dart # Radial speedometer
│   └── memory/
│       ├── controllers/memory_controller.dart
│       └── presentation/saved_places_screen.dart
└── native/
    ├── background_service.dart        # Android Foreground Service for GPS
    └── phone_bridge_handler.dart      # Dispatches incoming Pi commands to device
```

### Key Technical Choices
1. **State Management:** **Riverpod (`flutter_riverpod`)** or **Bloc (`flutter_bloc`)**. Riverpod is highly recommended for streaming WebSocket providers (`StreamProvider`) and decoupled audio services.
2. **Audio Streaming:**
   - Recording: Use **`record: ^5.1.2`**. Supports streaming 16,000 Hz, 16-bit linear PCM (`AudioFormat.pcm16bit`) directly to a Dart stream.
   - Playback: Use **`just_audio: ^0.9.36`**. Supports low-latency in-memory URL playback and continuous streaming from HTTP endpoints.
3. **Map Rendering:**
   - Use **`flutter_map: ^6.1.0`** with OpenStreetMap raster tiles (zero cost, no API keys needed) or Mapbox Vector Tiles.
   - Renders polyline coordinates directly from `NavigationRoute.polyline` (`[[lat, lon], ...]`).
4. **Android Background Location:**
   - Use **`geolocator: ^11.0.0`** combined with **`flutter_background_service: ^5.0.5`** to ensure location frames are continuously sent over `/ws/mobile` even when the screen is locked while riding.
