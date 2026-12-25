# Technical Risks, Edge Cases & Unknowns Audit

**Document ID:** `AUDIT-RISK-014`  
**Date:** November 2026  
**Auditor:** Senior Principal Systems Architect & Risk Assessor  
**Scope:** Comprehensive catalog of high-impact technical risks, unknowns, edge cases, and concrete mitigation plans.

---

## 1. Technical Risk Matrix

| Risk ID | Risk Description | Severity | Likelihood | Impact on Project | Concrete Mitigation Strategy |
|---|---|---|---|---|---|
| **RSK-01** | **Android Background Mic Killing:** Android 11-15 terminates mic capture or injects silence when app is backgrounded. | HIGH | HIGH | Cannot listen to hands-free wake phrases when screen is locked. | Use a mounted phone with `wakelock_plus` keeping the display awake on the bike handlebar, OR use Bluetooth headset media button click / push-to-talk. |
| **RSK-02** | **Cellular Network Drops & Socket Stalls:** Riding through cellular dead zones drops WebSockets; in-flight turns hang. | MEDIUM | HIGH | Voice turn stalls mid-sentence; app appears frozen. | Set 6-second timeout on LLM stream; use `connectivity_plus` with rapid exponential backoff (1s -> 2s -> 4s); drop stale audio backlog older than 5 seconds (`STT_MAX_STALE_S = 8.0`). |
| **RSK-03** | **Oracle Cloud Inactivity Reclamation:** Oracle reclaims Always Free VMs if CPU/network falls below 20% for 7 days. | HIGH | MEDIUM | Server shutdown; loss of access until manually restarted or re-provisioned. | Ensure background reminder loop and route monitoring run 24/7; configure a lightweight hourly cron job performing self-diagnostics. |
| **RSK-04** | **Edge-TTS Microsoft API Changes:** Edge-TTS relies on Microsoft Edge's internal cloud TTS endpoint, which could change or throttle without warning. | MEDIUM | LOW | Spoken voice audio fails; bot only outputs text. | Preserve fallback to Piper local ONNX TTS (`backend/models/en_GB-alan-medium.onnx`) or Google Gemini text-to-speech. |
| **RSK-05** | **Wind & Engine Noise in Helmet Intercoms:** High ambient acoustic noise on motorcycles causes false VAD speech triggering or corrupted STT. | HIGH | HIGH | False conversational turns triggered by engine/exhaust or wind roar. | Configure strict RMS energy gate (`STT_PREFILTER_RMS = 0.015`); enable keyword-only barge-in (`BARGE_IN_KEYWORDS_ONLY = true`); reject non-speech hallucinations via `_is_noise_transcript()`. |
| **RSK-06** | **Google Play Store Permission Rejection:** Play Store rejects app over `ACCESS_BACKGROUND_LOCATION` or `READ_CONTACTS`. | MEDIUM | MEDIUM | Delay in public store availability. | Submit video showing riding navigation need; use `ACTION_DIAL` (zero permissions) instead of `CALL_PHONE`; publish initially on Closed Internal Testing track (which has looser review requirements). |
| **RSK-07** | **Ephemeral Cloud Storage Data Loss:** Deploying to a container host without persistent volume wipes memory JSON files. | CRITICAL | LOW | Permanent loss of learned routines, places, and memories. | Explicitly mount host folder (`-v /opt/blueye/data:/app/data`); execute nightly automated tarball backups to Cloudflare R2 / Google Drive. |
| **RSK-08** | **Gemini 2.5 Multi-Key Deprecation / Quota Restrictions:** Google renames models or changes free tier limits. | LOW | MEDIUM | 404 or 429 errors on generation. | Autonomous Gemini Model Discovery & 7-Key Sticky Failover is already implemented and verified (`gemini_registry.py`), automatically discovering live models without code edits. |

---

## 2. In-Depth Edge Case Analysis

### 1. Cellular Network Handover During Active Audio Streaming
- **The Scenario:** While riding at 60 km/h, the phone transitions from a 5G tower to a 4G tower or passes through a tunnel while streaming PCM audio to `/ws/chat`.
- **Failure Mode:** TCP half-open socket; the server waits for stream completion while the client's network interface has changed IP.
- **Handling in Code:**
  - In `backend/api/websocket.py:597-600`: The server wraps LLM streaming in `asyncio.wait_for(timeout=15.0)`.
  - In Flutter: If no response frame arrives within 8 seconds after silence, the client aborts the turn, releases audio focus, and resets to idle.

### 2. Ambiguous or Noisy Speech Recognition Output
- **The Scenario:** Wind noise causes the STT engine to produce phantom bracketed tokens (e.g. `[music]`, `(silence)`, or timestamps `00:01:20`).
- **Handling in Code (`backend/api/websocket.py:78-100`):**
  - `_is_noise_transcript()` checks for regex patterns:
    ```python
    _TIMESTAMP_RE = re.compile(r"\d{1,2}:\d{2}")
    _BRACKET_RE = re.compile(r"^[\[\(\<].*[\]\)\>]$")
    ```
  - Any transcript matching these noise patterns is discarded silently before it reaches the Gemini brain.

### 3. Motorcycle Battery & Power Disconnects
- **The Scenario:** Phone is plugged into bike's USB charger. When the bike ignition is turned off at a traffic stop or petrol station, power cuts out.
- **Handling in Code:**
  - Android OS sends battery status update over `/ws/mobile`.
  - Flutter background service monitors battery level and switches GPS polling from 1 Hz to 0.2 Hz (every 5 seconds) when on battery power, saving phone battery.

---

## 3. High-Priority Unknowns Requiring Empirical Validation

1. **Helmet Microphone Quality:** Will the rider use a phone mounted in a cradle, wired earbuds, or a Bluetooth helmet intercom (e.g., Sena, Cardo, BluArmor)? Bluetooth SCO audio operates at 8kHz or 16kHz with distinct DSP compression that must be tuned for VAD sensitivity.
2. **Oracle Cloud Regional Availability:** Certain OCI regions (e.g. Mumbai, Hyderabad, Frankfurt) occasionally experience temporary capacity shortages when launching free Ampere A1 instances. *Action:* If VM creation shows "Out of capacity", retry via Terraform script or select an alternate availability domain within the home region.
3. **Play Store Closed Testing Requirements:** Google Play now requires 20 testers opted-in for 14 days before personal developer accounts can publish to production. *Action:* Internal testing track (up to 100 invited email accounts) can be used immediately with ZERO waiting period or tester count requirements for personal use!
