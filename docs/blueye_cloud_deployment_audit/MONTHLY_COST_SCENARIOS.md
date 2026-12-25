# Monthly Cost Scenarios (1 Personal User, `1 USD = ₹85`)

| Scenario | Daily App/Voice | Est. Monthly Bandwidth | EC2 `t4g.small` (Infra) | AI APIs (Gemini Free + Edge-TTS) | Supabase Free | Total Monthly Cost |
|---|---|---|---:|---:|---:|---:|
| **Light** | 30 min | ~200 MB | ~$14.23 (₹1,210) | $0.00 | $0.00 | **~$14.23 (₹1,210)** |
| **Normal** | 1 hour | ~400 MB | ~$14.23 (₹1,210) | $0.00 | $0.00 | **~$14.23 (₹1,210)** |
| **Heavy** | 2 hours | ~800 MB | ~$14.23 (₹1,210) | $0.00 | $0.00 | **~$14.23 (₹1,210)** |
| **Maximum** | 4 hours | ~1.5 GB | ~$14.23 (₹1,210) | $0.00 | $0.00 | **~$14.23 (₹1,210)** |

*(Note: Because EC2 is 24/7 flat-rate and <100 GB egress is free, infra cost is identical across 30m–4h/day. Dropping Public IPv4 via Cloudflare Tunnel reduces EC2 to **~$10.58/mo (₹899)**.)*
