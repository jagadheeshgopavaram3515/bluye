# AWS Cost Analysis (`ap-south-1` Mumbai)

**Official Pricing Sources (Verified Dec 6, 2026):**
- EC2 On-Demand: https://aws.amazon.com/ec2/pricing/on-demand/
- EBS & Public IPv4: https://aws.amazon.com/ebs/pricing/

## 1. AWS Free Plan
- New AWS accounts receive **$100–$200 in Free Plan credits** (valid up to 6 months, depending on eligibility). Once credits expire, standard on-demand rates apply.

## 2. EC2 Scenarios in `ap-south-1` (730 hrs/mo, 30 GB gp3 EBS @ $2.40/mo, Public IPv4 @ $3.65/mo, <100 GB egress = $0)

| Instance Type | Spec | Compute/mo | EBS (30 GB gp3) | Public IPv4 | Total USD/mo | Total INR/mo |
|---|---|---:|---:|---:|---:|---:|
| **`t4g.micro`** (ARM64) | 2 vCPU / 1 GiB | ~$4.09 | $2.40 | $3.65 | **~$10.14** | **~₹862** |
| **`t4g.small`** (ARM64) | 2 vCPU / 2 GiB | ~$8.18 | $2.40 | $3.65 | **~$14.23** | **~₹1,210** |
| **`t3.micro`** (x86_64) | 2 vCPU / 1 GiB | ~$8.03 | $2.40 | $3.65 | **~$14.08** | **~₹1,197** |
| **`t3.small`** (x86_64) | 2 vCPU / 2 GiB | ~$16.35 | $2.40 | $3.65 | **~$22.40** | **~₹1,904** |
| **`t3.medium`** (x86_64) | 2 vCPU / 4 GiB | ~$32.70 | $2.40 | $3.65 | **~$38.75** | **~₹3,294** |

- **AWS App Runner (1 vCPU / 2 GB, 24/7):** ~$25–$35/mo (no persistent local disk for `data/`).
- **AWS ECS/Fargate (0.5 vCPU / 1 GB, 24/7):** ~$20–$25/mo + EFS/RDS overhead.
*(Tip: Using Cloudflare Tunnel or IPv6 eliminates the $3.65/mo Public IPv4 charge on EC2.)*
