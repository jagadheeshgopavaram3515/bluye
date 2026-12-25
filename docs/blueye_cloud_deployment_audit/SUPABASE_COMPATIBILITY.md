# Supabase Free Integration & Compatibility Audit

- **Current State:** Blueye uses **zero PostgreSQL** today; all memory is stored in `data/memory_store/*.json` + `semantic.npy` (~214 KB).
- **Supabase Free Limits (Verified Dec 6, 2026):**
  - **500 MB** database storage, **5 GB/month** egress, **`pgvector` included free**, **pauses after 7 days of inactivity**.
- **Fit for 1 User (4h/day):** Easily fits within 500 MB and 5 GB egress (<50 MB/mo).
- **Migration Effort:** Requires writing a `psycopg`/`asyncpg` storage adapter replacing `JSONStore` (`backend/assistant/memory/schema.py`) and `VectorIndex` (`vector_index.py`). Not required if hosting on a persistent VM (EC2/OCI) with `/app/data` mounted.
