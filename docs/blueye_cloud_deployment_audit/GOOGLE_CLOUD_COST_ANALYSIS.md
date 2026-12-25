# Google Cloud Cost Analysis (`asia-south1` Mumbai)

**Official Pricing Sources (Verified Dec 6, 2026):**
- Cloud Run: https://cloud.google.com/run/pricing
- Compute Engine: https://cloud.google.com/compute/vm-instance-pricing

## 1. Free Trial vs. Ongoing Free Tier
- **$300 / 90-Day Free Trial:** Temporary credit only; expires after 90 days.
- **Cloud Run Always Free (`asia-south1` is Tier 1):** 180,000 vCPU-sec/mo, 360,000 GiB-sec/mo, 2M requests/mo.
- **Compute Engine Always Free (`e2-micro`):** **NOT available in `asia-south1` Mumbai** (restricted to `us-west1`, `us-central1`, `us-east1`).

## 2. Monthly Cost After Trial (`asia-south1` Mumbai, 1 USD = ₹85)
- **A. Cloud Run (with `min-instances=1` to keep WebSockets/workers alive, 1 vCPU / 512 MiB):** Exceeds free tier (2.63M sec/mo) -> **~$35–$45/mo (₹2,975–₹3,825/mo)** + requires external DB/storage.
- **B. Cloud Run (scale-to-zero, 1–4h/day active):** Fits within free tier (**$0/mo**), **but** breaks background reminders, drops idle WebSockets, and loses local JSON memory on every cold start.
- **C. Compute Engine (`e2-small`, 2 vCPU shared / 2 GB RAM, 30 GB pd-balanced, 24/7):** **~$15–$18/mo (₹1,275–₹1,530/mo)**.
