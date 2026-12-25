# Performance Model & Monthly Cost Estimate

**Document ID:** `AUDIT-COST-012`  
**Date:** November 2026  
**Auditor:** Senior Cloud Infrastructure & Cost Optimization Engineer  
**Scope:** Realistic resource utilization model and itemized monthly operating cost for a single-user personal deployment.

---

## 1. Single-User Runtime Resource Profile

### 1. Compute & Memory Consumption

| Subsystem / Process | Idle RAM | Active Peak RAM | CPU Usage (Idle) | CPU Usage (Active Turn) |
|---|---|---|---|---|
| **FastAPI + Uvicorn Core** | 85 MB | 120 MB | < 0.5% | 2 - 5% (1 core) |
| **EventDispatcher & Canonical Workers** | 25 MB | 45 MB | 0.0% | 1 - 3% |
| **Route Monitoring Loop (every 2s)** | 10 MB | 20 MB | 0.2% | 1 - 2% |
| **Reminder Companion Loop (every 30s)** | 5 MB | 15 MB | 0.0% | 0.5% |
| **Semantic Vector Index (`hash` backend)** | 0 MB | 0 MB | 0.0% | < 0.1% |
| **Semantic Vector Index (`all-MiniLM-L6-v2`)**| 420 MB | 480 MB | 0.0% | 15 - 25% (briefly on indexing) |
| **Cloud STT (`GeminiAudioSTT`)** | 15 MB | 35 MB | 0.0% | 1 - 3% (I/O bound) |
| **Local STT (`faster-whisper` tiny/small)** | 350 MB | 950 MB | 0.0% | 60 - 85% (CPU decode) |
| **Total System RAM (Recommended Cloud Config)**| **~160 MB** | **~240 MB** | **< 1%** | **~5 - 8%** |

*(Note: Recommended cloud container sets `MEMORY_EMBED_BACKEND=hash` and uses `GeminiAudioSTT` / phone-side STT, keeping active server memory well under 300 MB).*

---

### 2. Storage & Bandwidth Footprint

- **Storage on Disk:**
  - `canonical_memories.json` (~500 memories): **~1.2 MB**
  - `memory_graph.json`: **~250 KB**
  - `semantic.npy` (1,000 vectors): **~1.5 MB**
  - `personal_places.json` + `routines.json`: **< 50 KB**
  - Application Docker image: **~1.2 GB**
  - Total persistent storage needed: **< 5 GB** (easily fits in 50-200 GB free tiers).
- **Network Bandwidth (Estimated for 60 turns/day + 2 hours riding):**
  - Voice Uplink (16kHz PCM audio, ~5 sec/turn): `60 * 5 * 32 KB = 9.6 MB/day` -> **~290 MB/month**.
  - Voice Downlink (Edge-TTS MP3, ~15 words/turn): `60 * 25 KB = 1.5 MB/day` -> **~45 MB/month**.
  - GPS Telemetry (/ws/mobile at 0.5 Hz): `2 hrs * 3600s * 0.5 * 200 bytes = 720 KB/day` -> **~22 MB/month**.
  - Total Monthly Data Transfer: **< 1 GB/month** (OCI free tier provides 10,000 GB/month).

---

## 2. Itemized Monthly Operating Cost Breakdown

Here is the realistic, transparent cost breakdown for one personal user operating Blueye daily:

### A. Hosting Infrastructure: $0.00 / month
- **Provider:** Oracle Cloud Always Free (Ampere A1).
- **Allocation:** 4 OCPU, 24 GB RAM, 200 GB persistent block storage, 10 TB bandwidth.
- **Cost:** **$0.00** (Indefinitely free tier).

### B. Gemini LLM & Audio Speech Recognition: $0.00 / month
- **Provider:** Google AI Studio (Gemini 2.5 Flash / Flash-Lite).
- **Free Quota:** 15 RPM (Requests Per Minute), 1,500 RPD (Requests Per Day), 1,000,000 TPM (Tokens Per Minute) per API key.
- **Blueye Multi-Key Capacity:** With Blueye's **7-key rotation pool** (`backend/assistant/llm/gemini_keys.py`), the theoretical aggregate capacity is:
  - 105 Requests Per Minute.
  - 10,500 Requests Per Day.
- **Personal Daily Usage:** ~50 to 120 requests/day.
- **Cost:** **$0.00** (Zero billing incurred).

### C. Text-to-Speech (Edge-TTS): $0.00 / month
- **Provider:** Microsoft Edge TTS cloud service (`edge-tts`).
- **Cost:** **$0.00** (Public read-only service endpoint).

### D. Navigation & Routing (OpenRouteService & OSM): $0.00 / month
- **OpenRouteService Free Tier:** 2,000 directions requests/day, 40 requests/minute.
- **Personal Daily Usage:** ~10 to 30 route calculations and reroutes/day.
- **Nominatim Geocoding:** OpenStreetMap public tier (1 request/second).
- **Cost:** **$0.00**.

### E. Database & Storage: $0.00 / month
- **Storage:** Local persistent disk volume inside the Always Free VM.
- **Cost:** **$0.00**.

### F. Domain Name & SSL/TLS: $0.00 / month (or optional $10/year)
- **Option 1 (Free):** Use a free dynamic DNS hostname like DuckDNS (`blueye.duckdns.org`) or Cloudflare tunnel. Caddy provisions free Let's Encrypt certificates. **Cost: $0.00**.
- **Option 2 (Custom Domain):** Personal `.com` or `.dev` domain ($10 to $12 / year).

### G. One-Time Google Play Store Publishing Fee: $25.00 (One-Time)
- **Google Play Developer Account:** One-time registration fee of **$25.00 USD** (lasts indefinitely for publishing unlimited Android apps).

---

## 3. Total Financial Summary

| Cost Category | Monthly Recurring Cost | One-Time Cost |
|---|---|---|
| Cloud Hosting (Oracle Cloud VM) | **$0.00** | $0.00 |
| Gemini AI Model API (7 Keys) | **$0.00** | $0.00 |
| Edge-TTS Voice Generation | **$0.00** | $0.00 |
| Navigation & Maps (ORS + OSM) | **$0.00** | $0.00 |
| TLS Certificate (Let's Encrypt) | **$0.00** | $0.00 |
| Domain Name (DuckDNS) | **$0.00** | $0.00 |
| Google Play Developer Account | $0.00 | **$25.00** |
| **TOTALS** | **$0.00 / month** | **$25.00 one-time** |

> **Conclusion:** Blueye can be hosted, maintained, and operated **100% free of monthly recurring costs** for one personal user indefinitely.
