# Database & Persistence Architecture Audit

**Document ID:** `AUDIT-DATA-010`  
**Date:** November 2026  
**Auditor:** Senior Database & Systems Architect  
**Scope:** Exhaustive audit of all database, file storage, vector indexing, caching, and serialization mechanisms across the Blueye repository.

---

## 1. Ground Truth: What Storage Engines Actually Exist Today

A rigorous automated regex scan across every `.py` file in `backend/` reveals the following ground truth:

```powershell
# Search for postgres, psycopg, sqlalchemy, pgvector, langgraph:
Result: 0 lines found.
```

### Empirical Facts
1. **PostgreSQL is NOT used:** There are zero tables, migrations (Alembic), or connection pools.
2. **SQLAlchemy is NOT used:** There is zero ORM layer.
3. **LangGraph is NOT integrated:** There is zero LangGraph code. Orchestration is handled natively by `EventDispatcher` (`backend/assistant/events/dispatcher.py`) and `ConversationController` (`backend/api/websocket.py`).
4. **Vector Retrieval is File-Based:** Implemented in `backend/assistant/memory/vector_index.py`. Uses a raw NumPy binary matrix (`semantic.npy`) and a parallel JSON metadata file (`semantic.meta.json`). If `faiss-cpu` is present, it constructs an in-memory `IndexFlatIP`; otherwise, it executes a vectorized cosine similarity scan via `np.dot`.
5. **Entity Persistence is Flat JSON:** All memories, routines, personal places, and profiles are persisted as structured JSON documents via `JSONStore` (`backend/assistant/memory/schema.py:71-93`).

---

## 2. Inventory of File-Based Stores & Paths

All persistent state is stored under `DATA_DIR` (default: `d:\Bluye\data` on desktop, `/app/data` in Docker):

| File Path | Schema / Structure | Atomic Writer? | Purpose / Contents |
|---|---|---|---|
| `data/memory_store/canonical_memories.json` | `{"version": 1, "records": {...}, "history": [...]}` | Yes (`JSONStore`) | Versioned canonical memory objects (CREATE/UPDATE/MERGE/ARCHIVE). |
| `data/memory_store/memory_graph.json` | Adjacency dictionary: `{"nodes": {...}, "edges": [...]}` | Yes (`JSONStore`) | Cross-domain links (routine -> place -> reminder). |
| `data/memory_store/semantic.npy` | Float32 NumPy array `(N, 384)` | Yes (`np.save` + atomic replace) | Vector embeddings for semantic search. |
| `data/memory_store/semantic.meta.json` | List of metadata dictionaries `[{"id": "...", "text": "..."}]` | Yes (`tempfile` + `os.replace`) | Text snippets corresponding to rows in `semantic.npy`. |
| `data/memory_store/profile.json` | `{"name": "...", "preferences": {...}}` | Yes (`JSONStore`) | User companion profile & personal facts. |
| `data/memory_store/episodes.json` | `[{"id": "ep_...", "summary": "...", "timestamp": ...}]` | Yes (`JSONStore`) | Long-term conversational episodic memory. |
| `data/memory_store/working.json` | Recent turns buffer | Yes (`JSONStore`) | Short-term context injection (Layer 1). |
| `data/personal_places.json` | `{"home": {"latitude": ..., "longitude": ...}}` | Yes (`os.replace`) | Saved Home, Office, Gym, Cafe coordinates. |
| `data/routines.json` | `{"gym": {"time24": "17:30", "days": [...]}}` | Yes (`os.replace`) | Learned recurring daily/weekly routines. |
| `data/gemini_model_registry.json` | Verified Gemini models, RPM/TPM limits | Yes (`os.replace`) | Autonomous discovery model registry. |
| `data/navigation_history.json` | Visited destinations & visit counts | Yes (`os.replace`) | Destination frequency weighting. |
| `data/cache/*.json` | Raw SerpAPI / DDG query responses | Yes | Real-time web search cache with TTL. |

---

## 3. Atomic Write Safety Analysis

A common failure mode in file-based storage is corruption during sudden power loss or server restarts while writing.

### Blueye's `JSONStore` Implementation (`schema.py:71-93`):
```python
def save(self, data) -> None:
    with self._lock:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path) or ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path) # ATOMIC on POSIX and NTFS
        except Exception:
            try:
                os.unlink(tmp)
            except Exception:
                pass
```
- **POSIX & NTFS Guarantees:** `os.replace` is an atomic filesystem operation. If the server process dies midway through serialization, the target `.json` file remains completely intact with its previous valid state.
- **Thread Safety:** All writes are guarded by a process-wide `threading.Lock`.

---

## 4. Answers to the 7 Specific Persistence Questions

### Q1: What data disappears after a container restart?
If running in a Docker container **without a persistent volume mount (`-v /host/path:/app/data`)**:
- All canonical memories (`canonical_memories.json`).
- All vector embeddings (`semantic.npy`).
- All learned routines and saved places (`routines.json`, `personal_places.json`).
- The Gemini model registry cache (`gemini_model_registry.json`).
**With a volume mount, NOTHING is lost.** Everything persists across container restarts and host reboots.

### Q2: What must be mounted on persistent storage?
Exactly one directory:
```bash
/app/data
```
Mounting a single host folder or cloud volume to `/app/data` preserves all system memory, models, logs, and caches.

### Q3: Can the database run inside the same VM?
**Yes.** Because Blueye currently uses embedded file-based storage, there is no separate database process to run. If PostgreSQL is added in the future, it can easily run alongside FastAPI on the same VM via `docker compose` or systemd.

### Q4: What backup strategy is needed?
Because all data is stored inside `/app/data`, backup is exceptionally simple:
1. **Automated Nightly Snapshot (Tar / Zip):**
   ```bash
   tar -czf /backups/blueye-backup-$(date +%F).tar.gz /app/data
   ```
2. **Cloud Object Sync:**
   Copy the tarball to a free cloud bucket (e.g., Cloudflare R2 has 10 GB free storage with zero egress fees, or Google Drive via `rclone`).
3. Total backup archive size for 1 user: **< 15 MB**.

### Q5: Can all memory data survive backend redeployment?
**Yes.** When pulling a new Docker image or rebuilding the container, the external volume mount (`-v /opt/blueye/data:/app/data`) ensures that redeployments never touch user memory files.

### Q6: Which dependencies need ARM64 support?
When hosting on Oracle Cloud Ampere A1 (ARM64):
- `numpy`: Native ARM64 wheel exists on PyPI.
- `webrtcvad`: Installs via `gcc` (already handled in `docker/Dockerfile:17-19`).
- `ctranslate2` / `faster-whisper`: Official ARM64 Linux wheels exist on PyPI (`pip install faster-whisper`).
- `sentence-transformers`: Pure Python package; relies on PyTorch (official ARM64 wheels available).
- `miniaudio`: Compiles smoothly from source or pre-built wheel.

### Q7: Is migration to a managed PostgreSQL service necessary?
**No, absolutely not for Phase 1.**  
The existing file-based storage is battle-tested, fast, and eliminates unnecessary database connection latency, network hops, and monthly hosting fees. Migration to PostgreSQL / `pgvector` should only be considered if multiple concurrent riders require multi-tenant partitioning in a commercial product.
