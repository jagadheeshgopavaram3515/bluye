# Frontend feature inventory
Evidence: dashboard/app, dashboard/components, dashboard/services, package.json, globals.css, tailwind.config.ts and layout.tsx. VERIFIED means present in inspected source; inclusion in a route is distinguished from mere existence. Runtime appearance REQUIRES TESTING.
| Screen/component | Current functionality | Dependencies | Flutter migration | Notes |
|---|---|---|---|---|
| app/page.tsx Page | Cluster, avatar, voice banner, navigation overlay, clear route | React state, connectDashboard, route polling | PORT Stack with coordinated state | Fixed 1280x720 stage scaled to viewport |
| app/map/page.tsx MapPage | Full-screen live GPS/map, loading fallback | dynamic LiveMap, Leaflet | PORT map screen | Separate route |
| app/vad-test/page.tsx VadTestPage | Capture diagnostics, start/stop, idle watch, export report | browser audio | PORT diagnostic screen | Developer feature, retain behind diagnostics |
| app/reaction-test/page.tsx ReactionTestPage | Trigger three reactions/Talking, inspect completion logs | BluyeAvatar, console interception | PORT reaction harness | Developer route |
| app/layout.tsx | Metadata, viewport, Rajdhani font | next/font/google | ADAPT bundled font/layout | Preserve typography; verify font asset license |
| BluyeAvatar | Startup, idle/listening/thinking/talking pools, reaction video/audio, beast transitions, per-turn state | HTML media, effects, CustomEvent | PORT Flutter media coordinator | Preserve filenames and completion/cancellation semantics |
| VoiceController | Mic/VAD, chat socket, reply TTS, reaction sequencing, tap-to-start, navigation speech | Web Audio, fetch, websocket | PORT Dart coordinator + Kotlin capture | Not a text chat screen |
| VoiceBanner | Spoken reply overlay | React | PORT caption widget | Preserve native-script rendering |
| StatusBar, Speedometer | Time/status and motorcycle telemetry presentation | timers/SVG/styles | PORT widgets/CustomPainter | Telemetry source must remain explicit |
| BackendStatus | Health polling and state/mode | /health | ADAPT local runtime health | A local health display replaces server reachability |
| MusicPanel | Track/artist/play state, local play toggle | state props | ADAPT actual MediaSession | A visual toggle is not proof of phone transport execution |
| navigation/LiveMap | Rider marker, heading, route, ETA and maneuver presentation | Leaflet, tile requests, GPS/route polling | PORT map adapter | Map tiles and route data have independent network dependencies |
| NavigationClarify | Candidate choices/cancel | API services | PORT selection sheet | Preserve ambiguity handling |
| NavigationPanel, MapPanel, MiniRouteMap | Supporting map/nav displays | props, Leaflet where used | PORT if used; retain equivalents | Component existence is not route reachability proof |
| GpsDebugStatus | GPS status, refresh/toggle | polling | PORT diagnostics | Preserve debugging |
| FuelCard, BatteryCard | Telemetry cards | props | PRESERVE capability | Not rendered in current home Page; do not silently delete assets |
| Avatar.tsx | Alternate video avatar | media refs | ADAPT/archive after reachability review | Different from main BluyeAvatar |
| services/bluyeApi.ts | Types, snapshots, reconnect/recovery, navigation/GPS actions, demo data | HTTP/WS | PORT typed in-process repositories | Keep demo data distinguishable from real data |
| services/interviewApi.ts, page.interview.bak | Separate interviewer API contract/backup | localhost:8000 contract | ADAPT only if product owner retains | Not an active Next route; server implementation/reachability UNKNOWN |
| Expo Home/Dashboard/System/Logs/Settings | Companion diagnostics, connection settings, GPS and command status | BluyeMobile/app/AppNavigator.js | PORT relevant controls/settings | Existing secondary client, not standalone brain |

No pages/ directory or dashboard hooks/contexts/store folders were established in the inspected inventory. No active web sidebar, login, general chat editor, or settings route was established; do not invent them. Expo does have SettingsScreen. Keyboard-specific production controls were not established. Loading map, mic unlock overlay, health/disconnection and media failure paths must be acceptance-tested.

Visual contract VERIFIED: globals.css background #05080f, cyan #3bc9ff, text #eaf4ff; panels rgba(8,16,30,.72), cyan borders, radius 16; Rajdhani 400–700. Tailwind adds redline #ff3b46 and amber #ffb02e. Preserve video base, vignette, non-blurred translucent panels, glow and pulse. Framer Motion drives visibility transitions. Landscape fidelity first; portrait layout is an ADAPT decision, not an existing design.

