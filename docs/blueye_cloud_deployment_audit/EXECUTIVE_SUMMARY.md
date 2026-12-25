# Blueye — Cloud Deployment & Cost Audit: Executive Summary

**Audit Date:** December 6, 2026 (`2026-12-06`)  
**Project:** `D:\Bluye`  
**Scope:** Strictly READ-ONLY codebase & cloud cost audit (AWS vs. Google Cloud + Supabase Free) for one personal user.  
**Exchange Rate Assumption:** `1 USD = ₹85.00 INR`

---

## 1. Key Findings & Reality Check

1. **Architecture Is Stateful & Event-Driven:**  
   The backend (`backend/api_server.py` -> `backend/api/fastapi_app.py`) runs **Uvicorn/FastAPI** with three WebSockets (`/ws/chat`, `/ws/dashboard`, `/ws/mobile`), three asyncio loops (`dashboard.run_watchdog()`, `route_manager.run_monitoring_loop()`, `run_reminder_loop()`), and background daemon threads (`EventDispatcher`, `CanonicalMemoryWorker`).
2. **No PostgreSQL / No LangGraph Today:**  
   All persistence is **file-based** under `DATA_DIR` (`JSONStore` + `semantic.npy` / `semantic.meta.json`). Zero `psycopg`, `sqlalchemy`, `pgvector`, or `langgraph` code exists.
3. **No Paid Google Cloud STT (`google-cloud-speech`):**  
   STT uses **`GeminiAudioSTT`** (`backend/assistant/stt/cloud.py`) via `google-genai` multimodal audio (`audio/wav`), with local `faster-whisper` as fallback.
4. **Cloud Run vs. AWS EC2 Verdict:**  
   - **Google Cloud Run** is **poorly suited** without refactoring: scale-to-zero kills `run_reminder_loop()`, `route_manager.run_monitoring_loop()`, and `EventDispatcher`, drops WebSockets, and wipes ephemeral JSON/NumPy memory unless externalized.
   - **AWS EC2 (`t4g.small` ARM64, 2 vCPU, 2 GiB RAM in `ap-south-1` Mumbai)** runs the **entire existing Docker backend as-is** for **~$14.23/month (~₹1,210/mo)** after free credits expire (or **~$10.58/month** if using IPv6/Cloudflare Tunnel without a public IPv4).
   - **₹0/month Infrastructure?** Possible **only** via Oracle Cloud Always Free (ARM64, 4 OCPU / 24 GB RAM) or self-hosting at home, **not** on AWS or GCP after their 90-day / free-plan credits expire.
