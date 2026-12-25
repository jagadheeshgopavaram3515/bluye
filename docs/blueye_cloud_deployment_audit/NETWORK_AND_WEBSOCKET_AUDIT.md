# Network & WebSocket Audit

- **WebSockets:** `/ws/chat` (voice/text), `/ws/dashboard` (state push), `/ws/mobile` (GPS + phone bridge).
- **Idle vs. Active:** Connections stay open while the app is open (25s heartbeat ping). `mobile_gps.py` marks GPS stale after `20s`.
- **Cloud Run Impact:** Cloud Run has a 60-min max WebSocket request timeout and kills idle background loops when scaled to zero.
- **EC2 Docker Compose:** Keeps WebSockets, `EventDispatcher`, `route_manager.run_monitoring_loop()`, and `run_reminder_loop()` alive 24/7 with zero refactoring.
