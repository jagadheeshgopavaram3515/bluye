# Security, Privacy & Google Play Store Readiness Audit

**Document ID:** `AUDIT-SEC-011`  
**Date:** November 2026  
**Auditor:** Senior Security Engineer & Android Compliance Specialist  
**Scope:** Security audit of secrets, TLS/HTTPS, authentication, audio data retention, and Google Play Store Developer policy compliance.

---

## 1. Secrets & API Key Protection

### Current State in Codebase
- **Environment Variables Only:** All keys (`GEMINI_API_KEY_1..7`, `GOOGLE_API_KEY`, `SERPAPI_KEY`, `OPENROUTESERVICE_API_KEY`) are read exclusively from environment variables via `backend/assistant/config.py` using `dotenv`.
- **Zero Secrets in Git:** `backend/.env` is ignored in `.gitignore`. Only `.env.example` is committed.
- **Frontend Isolation:** Neither the Next.js frontend nor the mobile bridge receives third-party API keys. The OpenRouteService key is resolved entirely server-side in `backend/navigation/route_engine.py:46-48` and stripped from client route payloads.

### Recommendation for Mobile Migration
- **NEVER bundle API keys into the Flutter APK.**  
  All calls to Google Gemini, OpenRouteService, SerpAPI, and Edge-TTS must remain behind the FastAPI backend. The Flutter app only communicates with the Blueye backend over HTTPS / WSS.

---

## 2. Network Security & Authentication

### 1. Current Vulnerability: Wildcard CORS & Unauthenticated WebSockets
- In `backend/api/fastapi_app.py:148-151`:
  ```python
  app.add_middleware(
      CORSMiddleware, allow_origins=["*"], allow_credentials=False,
      allow_methods=["*"], allow_headers=["*"],
  )
  ```
- Any client that discovers the server's public IP address could send messages to `/ws/chat`, consume the user's Gemini quota, or read location data.

### 2. Remediation for Public Cloud Deployment
Implement lightweight Bearer Token Authentication via FastAPI middleware and WebSocket headers/query tokens:
1. Define `BLUEYE_SECRET_TOKEN=a_random_64_char_hex_string` in the cloud `.env`.
2. Update FastAPI to require `Authorization: Bearer <token>` on REST endpoints, and `token=<token>` on WebSocket connections (`/ws/chat?token=...`).
3. Store the token securely in the Flutter application using **`flutter_secure_storage`** (which leverages Android Keystore / EncryptedSharedPreferences).

---

## 3. Reverse Proxy & HTTPS / WSS (TLS)

Mobile platforms (Android 9+) enforce **Cleartext Traffic restrictions** by default (`CLEARTEXT_COMMUNICATION_NOT_PERMITTED`). Connecting to raw `ws://<ip>:8080` or `http://<ip>:8080` will fail on production Android builds unless network security config is relaxed.

### Recommended Production Solution: Caddy Reverse Proxy
Place **Caddy** in front of the FastAPI Docker container on the cloud VM:
```caddy
# /etc/caddy/Caddyfile
blueye.yourdomain.com {
    reverse_proxy localhost:8080 {
        # WebSocket headers are handled automatically by Caddy
    }
}
```
- Caddy automatically provisions and renews **free Let's Encrypt SSL/TLS certificates**.
- Flutter communicates securely over `https://blueye.yourdomain.com` and `wss://blueye.yourdomain.com`.

---

## 4. Google Play Store Policy Compliance & Sensitive Permissions

To publish Blueye on the Google Play Store, the app must satisfy Google Play Developer Program policies regarding sensitive user data.

### 1. Microphone (`RECORD_AUDIO`)
- **Policy Rule:** Apps requesting microphone access must explain why audio is recorded and ensure recordings are not sold or transferred.
- **In-App Disclosure:** Display a prominent disclosure prior to requesting permission:  
  *"Blueye needs microphone access to listen to your voice commands and navigate hands-free while riding."*
- **Audio Retention:** Audio is processed in memory for speech recognition and immediately discarded. State explicitly in your Privacy Policy: *"Voice recordings are streamed in real-time to your private assistant backend and are never retained on disk or shared with third-party advertisers."*

### 2. Location (`ACCESS_FINE_LOCATION` & `ACCESS_BACKGROUND_LOCATION`)
- **Policy Rule:** Google Play strictly reviews background location (`ACCESS_BACKGROUND_LOCATION`).
- **Play Console Submission Requirement:** You must submit a short video demonstration showing why background location is essential:  
  *Show that the rider puts the phone in their pocket or switches screens, and Blueye continues providing turn-by-turn voice alerts and reroutes.*
- **Notification:** A persistent foreground notification must remain visible while location tracking is active.

### 3. Contacts (`READ_CONTACTS`)
- **Policy Rule:** Accessing device contacts requires clear user justification.
- **Disclosure:** *"Blueye accesses your contacts solely to allow you to initiate hands-free phone calls by speaking a contact's name (e.g., 'Call Mom'). Contact data is never uploaded to external servers or stored in cloud databases."*

### 4. Phone Calling (`CALL_PHONE` vs `ACTION_DIAL`)
- **Google Play Risk:** Google Play frequently rejects personal apps requesting `CALL_PHONE` unless they are default phone handlers.
- **Recommended Play Store Implementation:** Use **`ACTION_DIAL`** via `url_launcher`. This launches the system dialer with the phone number pre-filled. It requires **ZERO permissions**, eliminating any risk of Play Store rejection!

---

## 5. Privacy Policy Checklist

Before publishing to Google Play, host a simple markdown/HTML Privacy Policy (e.g. on GitHub Pages) disclosing:
1. **Developer Identity:** State that the app is an AI companion for personal use.
2. **Data Collected:**
   - Microphone audio: Processed live in memory; not recorded permanently.
   - GPS coordinates: Used solely for calculating routes and ETA.
   - Device status (Battery level): Used to display remaining charge on your dashboard.
3. **Third-Party Processors:** Disclose usage of Google Gemini API (for conversational generation) and OpenRouteService (for routing geometry).
4. **Data Deletion:** Provide a simple method (or contact email) for deleting stored user profile memories.
