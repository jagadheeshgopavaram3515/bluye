# Bluye Frontend — Dragon Avatar Dashboard (placeholder)

Planned (per the Bluye design doc): a fullscreen **Chromium kiosk** web app on the
Raspberry Pi 5-inch display showing:

- the animated **Bluye dragon** avatar (idle / listening / thinking / happy / alert / sleep / excited),
- the live dashboard (speed, RPM, fuel, temp, navigation, current song, time),
- a call UI for smart call management.

**Stack:** HTML + CSS + JavaScript, Canvas/CSS animations (Framer Motion for
transitions), a WebSocket client connecting to the Python backend
(`backend/api/websocket.py`) on localhost.

This folder is a scaffold only — not built yet. The backend voice engine
(`backend/assistant/`) runs independently and is fully functional today.
