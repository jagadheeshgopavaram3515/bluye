# Final Provider Recommendation

| Deployment | Trial / Free Allowance | Monthly Cost After Trial | Suitability for Blueye |
|---|---|---|---|
| **AWS EC2 (`t4g.small` Mumbai)** | $100–$200 Free Plan credits | **~$14.23/mo (₹1,210)** *(~$10.58 w/o IPv4)* | **BEST AWS/GCP FIT** (Runs existing Docker 24/7 as-is) |
| **Google Compute Engine (`e2-small` Mumbai)** | $300 / 90-day trial | **~$15–$18/mo (₹1,275–₹1,530)** | **Good** (Same VM model, slightly pricier) |
| **Google Cloud Run** | 180k vCPU-s + 360k GiB-s/mo | $0 (scale-to-zero) / ~$35–$45 (`min=1`) | **Poor** (Breaks background workers & wipes local JSON) |
| **AWS App Runner / ECS Fargate** | Free Plan credits | ~$20–$35/mo | **Poor** (No persistent local disk for `data/`) |

### Direct Answers
1. **Best Provider (AWS vs GCP):** **AWS EC2 (`t4g.small` in `ap-south-1` Mumbai)**.
2. **Single EC2 VM?** Yes — runs FastAPI, WebSockets, Memory V2, and `/app/data` volume cleanly.
3. **Cloud Run without changes?** No — scale-to-zero breaks background loops and wipes local JSON.
4. **Cheapest after trial:** `t4g.micro` (~$10.14/mo) or `t4g.small` (~$14.23/mo); **₹0/mo** is only possible on **Oracle Cloud Always Free** or home self-hosting.
5. **Minimum safe config:** 2 vCPU / 2 GB RAM (`t4g.small`) with `MEMORY_EMBED_BACKEND=hash` and `GeminiAudioSTT`.
