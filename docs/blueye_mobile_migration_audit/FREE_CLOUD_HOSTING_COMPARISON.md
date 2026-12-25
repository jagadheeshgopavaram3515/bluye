# Free & Low-Cost Cloud Hosting Feasibility Audit

**Document ID:** `AUDIT-CLOUD-009`  
**Date:** November 2026  
**Auditor:** Senior Cloud Infrastructure & DevOps Engineer  
**Scope:** Rigorous, evidence-based evaluation of free cloud hosting platforms for the Blueye Python backend, WebSockets, background workers, and persistent storage.

---

## 1. Blueye Backend Workload Requirements

To determine which platform is viable, we must define Blueye's exact runtime profile:

1. **Continuous Always-On Execution:** The companion reminder loop (`run_reminder_loop`, every 30s) and route monitoring loop (`run_monitoring_loop`, every 2s) must run 24/7. **Any platform that sleeps after 15 minutes of inactivity will break Blueye.**
2. **Stateful Persistent Storage:** Atomic JSON writes (`canonical_memories.json`, `memory_graph.json`, `personal_places.json`, `routines.json`) and vector arrays (`semantic.npy`) must survive restarts and deployments.
3. **Long-Lived WebSockets:** `/ws/chat`, `/ws/dashboard`, and `/ws/mobile` maintain persistent duplex connections with heartbeat pings every 25 seconds.
4. **RAM Footprint:**
   - With `MEMORY_EMBED_BACKEND=hash` & `GeminiAudioSTT`: **~180 MB - 300 MB RAM**.
   - With local `all-MiniLM-L6-v2` (`sentence-transformers`): **~650 MB - 900 MB RAM**.
   - With local `faster-whisper` (CTranslate2 CPU): **~800 MB - 1.4 GB RAM**.

---

## 2. Cloud Provider Evaluation Matrix

| Provider & Tier | Free Compute & RAM | Persistent Disk | Sleep / Idle Behavior | Background Workers | WebSocket Limits | Credit Card Required? | Free Indefinitely? | Overall Suitability |
|---|---|---|---|---|---|---|---|---|
| **Oracle Cloud Always Free (Ampere A1)** | **4 OCPUs (ARM64), 24 GB RAM** (can split into 1-4 VMs) | **200 GB Block Storage** (persistent boot/data) | **NEVER SLEEPS** (Dedicated Always-On VM) | **100% Full support** (systemd / Docker daemon) | Unlimited, persistent | **YES** (for identity verification at signup) | **YES (Indefinite Always Free)** | **PERFECT FIT (Rank 1)** |
| **Oracle Cloud Always Free (AMD x86)** | 2 VMs, 1/8 OCPU, 1 GB RAM each | 50 GB per VM | Never sleeps | Full support | Unlimited | YES | YES (Indefinite) | Good (1GB RAM requires `hash` embedder) |
| **Google Cloud Run (Free Allowance)** | 2M requests/mo, 360k GB-sec, 180k vCPU-sec | **NO (Ephemeral)** | **SCALES TO ZERO** when idle | **FAILS:** CPU throttled/killed when no active request | Supported (60 min timeout) | **YES** (GCP Billing account mandatory) | YES (Allowance renews monthly) | **UNSUITABLE** (breaks reminder loops & wipes disk) |
| **Render Free** | 0.1 CPU, 512 MB RAM | **NO (Ephemeral)** (wiped on every restart) | **SLEEPS after 15 min** inactivity | **FAILS:** Background loops stop during sleep | Dropped when sleeping | **NO** (No card for free tier) | Suspends after 750 free hrs/mo | **UNSUITABLE** (breaks memory & background tasks) |
| **Koyeb Free** | 0.1 vCPU, 512 MB RAM (Nano instance) | **NO (Ephemeral)** | Stays awake if pinged | Partial (tight 512MB RAM cap) | Supported | **NO** | 1 service free | **UNSUITABLE** (No disk, severe RAM bottleneck) |
| **Hugging Face Spaces (Free CPU)** | 2 vCPU, 16 GB RAM | **NO (Ephemeral)** (Persistent disk is $5/mo) | **SLEEPS after 48h** without traffic | Runs while awake | Supported | **NO** | YES (for public demos) | **POOR** (ToS violation for private bots, sleeps) |
| **Fly.io** | None (Free tier discontinued) | Paid only | N/A | N/A | N/A | YES | NO (Credit card charged for usage) | **DISQUALIFIED** |
| **Self-Hosted Raspberry Pi / Old Laptop** | Hardware dependent (e.g. 4GB RAM) | Local SSD/SD card | **NEVER SLEEPS** | 100% Full support | Unlimited | **NO** | **YES (Zero cloud cost)** | **EXCELLENT FALLBACK** |

---

## 3. Deep Dive into Oracle Cloud Infrastructure (OCI) Always Free

### Official Specification (Verified from Oracle Cloud Docs)
- **Architecture:** ARM64 (Ampere Altra processor).
- **Cores & Memory:** 4 OCPU and 24 GB of RAM, fully allocated to 1 instance or distributed across up to 4 instances.
- **Boot Storage:** 200 GB total free block volume across the tenancy.
- **Bandwidth:** 10 TB per month outbound data transfer (Blueye's voice audio consumes < 5 GB/month).
- **Public IP:** 1 Free reserved public IPv4 address.
- **Operating System:** Ubuntu 24.04 LTS / 22.04 LTS ARM64 or Oracle Linux.

### Compatibility with Blueye Backend
- Blueye already provides ARM64 Docker support in [docker/Dockerfile](file:///d:/Bluye/docker/Dockerfile#L6):
  ```dockerfile
  # For Raspberry Pi 5 / ARM64:
  # docker buildx build --platform linux/arm64 -f docker/Dockerfile -t bluye-backend .
  ```
- Fast CTranslate2 / `faster-whisper` and `sentence-transformers` have native pre-compiled ARM64 Linux wheels on PyPI.
- With **24 GB of RAM**, Blueye can run local Whisper, full sentence embeddings, and FastAPI simultaneously with 90% memory headroom to spare!

### Critical OCI Policies to Keep in Mind
1. **Credit Card Verification:** Oracle requires a credit or debit card during registration. It performs a temporary $1 authorization hold which is immediately refunded. It does NOT charge the card as long as you stay within the "Always Free" resource limits.
2. **Idle Resource Reclamation Policy:** Oracle reserves the right to reclaim Always Free compute instances that are deemed idle for 7 consecutive days:
   - CPU utilization less than 20% over 7 days.
   - Network utilization less than 20%.
   - Memory utilization less than 20%.
   *Mitigation:* Running Blueye's reminder worker, route monitoring, and a lightweight cron job ensures the instance is never classified as inactive.

---

## 4. Alternative: Zero-Card "Free Forever" Fallback Architecture

If the user does **not** possess a credit card or cannot pass OCI verification, what is the best alternative?

### The "Decoupled Serverless" Architecture (100% Free, No Credit Card)
Because no free host offers persistent disk and 24/7 background loops simultaneously without a card, we must decouple persistence:

```
┌─────────────────────────────────┐
│       Android Phone (Flutter)   │
└──────────────┬──────────────────┘
               │ (WebSockets & Audio)
               ▼
┌─────────────────────────────────┐
│     Render Free / Koyeb Free    │  <-- Free Python Web Service
│     - FastAPI + Edge-TTS        │      Kept awake by uptime ping (e.g. UptimeRobot)
│     - Gemini 7-Key LLM          │
└──────────────┬──────────────────┘
               │
               ▼
┌─────────────────────────────────┐
│     Supabase / Neon Free Tier   │  <-- Free Managed PostgreSQL + pgvector
│     - No credit card required   │      Stores memories, routines, and places
│     - 500 MB persistent storage │      Survives container wipes!
└─────────────────────────────────┘
```

- **Pros:** Does not require any credit card.
- **Cons:** Higher operational complexity. Requires writing a database adapter replacing `JSONStore` with Supabase/PostgreSQL REST or psycopg3.
- **Recommendation:** **Oracle Cloud Always Free is far superior** because it runs the existing Python backend and file storage directly without changing a single line of storage code.
