# Security & Deployment Readiness Audit

Before exposing `bluye-backend` to the public internet:
1. **CORS (`backend/api/fastapi_app.py:148-151`):** Currently `allow_origins=["*"]` — restrict or pair with Bearer token auth.
2. **Authentication:** Zero auth on REST (`/chat`, `/tts`, `/api/navigation/*`) and WebSockets (`/ws/chat`, `/ws/mobile`). Add a `BLUEYE_SECRET_TOKEN` check before public deployment.
3. **TLS/HTTPS:** Android 9+ blocks cleartext `http://`/`ws://`. Place **Caddy** or **Nginx** in front of Uvicorn for automatic Let's Encrypt `https://`/`wss://`.
4. **Secrets:** `.env` is gitignored and keys stay server-side; never bundle API keys in Flutter.
5. **Backups:** Back up `/app/data` (`memory_store/`, `routines.json`, `personal_places.json`) nightly.
