# Blueye Memory Intelligence V2 Audit

**Document ID:** `AUDIT-MEM-005`  
**Date:** November 2026  
**Auditor:** Senior Software Architect & AI Systems Specialist  
**Scope:** In-depth audit of the Memory Intelligence V2 subsystem, event bus, canonical lifecycle, graph architecture, and semantic vector retrieval.

---

## 1. Subsystem Architecture Overview

Memory Intelligence V2 is a **zero-latency, event-driven background intelligence subsystem**. It was designed specifically so that memory extraction, entity linking, and vector indexing never block the voice conversation hot path.

```
[Voice Turn Ends] ─── publish_conversation_finished()
                               │
                               ▼ (Async in-memory queue)
                    [EventDispatcher Thread]
                               │
                               ├─► [Memory Understanding Layer (understanding.py)]
                               │     ├─ Deterministic regex / heuristics
                               │     ├─ Multilingual cues (Telugu, Hindi, English)
                               │     └─ Emits: MemoryUnderstoodEvent
                               │
                               ▼
                    [CanonicalMemoryWorker Thread]
                               │
        ┌──────────────────────┼──────────────────────┐
        ▼                      ▼                      ▼
[Lifecycle Store]      [Memory Graph]         [Semantic Indexer]
(canonical_memories)   (memory_graph.json)    (VectorIndex: .npy / .meta.json)
- Action: CREATE/MERGE - Node connections     - Local all-MiniLM-L6-v2
- Versioning           - routine->place       - Cosine retrieval
```

---

## 2. Component-by-Component Implementation Audit

### 1. Canonical Schema (`backend/assistant/memory/schema.py`)
- **Status:** IMPLEMENTED AND VERIFIED.
- **Evidence:** `MemoryObject` dataclass (lines 10-30) contains: `id` (e.g., `cm_...`), `type`, `language`, `confidence`, `importance`, `source`, `created_at`, `updated_at`, `payload`.
- **Supported Types (`registry.py:12-25`):** `routine`, `personal_place`, `reminder`, `goal`, `project`, `preference`, `identity`, `relationship`, `skill`, `habit`, `profile`, `emotion`, `episode`, `calendar`.

### 2. Memory Understanding Layer (`backend/assistant/memory/understanding.py`)
- **Status:** IMPLEMENTED AND VERIFIED.
- **Evidence:** Lines 1-271. Deterministic multilingual parser. Recognizes Telugu terms (`జిమ్` - gym, `ఆఫీస్` - office, `ఇంటి` - home, `ప్రతిరోజు` - every day, `కి`/`కు` - time suffixes), Hindi terms (`बजे`, `हर दिन`, `रोज़`, `घर`, `काम`), and English.
- **Zero LLM Overhead:** Runs purely on compiled regular expressions and rules; consumes zero Gemini API quota.

### 3. Lifecycle Manager (`backend/assistant/memory/lifecycle.py`)
- **Status:** IMPLEMENTED AND VERIFIED.
- **Evidence:** `CanonicalMemoryStore` implements versioned mutations:
  - `CREATE`: Initial insertion (version 1).
  - `UPDATE`: Increments version, preserves created timestamp.
  - `MERGE`: Deep merges previous payload with new attributes.
  - `ARCHIVE` / `DEACTIVATE` / `DELETE`: Flips `active=False` while preserving history.
  - `RESTORE`: Flips `active=True`.
- **Storage:** Persisted to `data/memory_store/canonical_memories.json` via atomic `JSONStore`.

### 4. Memory Graph (`backend/assistant/memory/graph.py`)
- **Status:** IMPLEMENTED AND VERIFIED.
- **Evidence:** `MemoryGraph` links cross-domain entities:
  - `routine:<act>` -> `personal_place:<slot>` -> `navigation:<slot>`
  - `routine:<act>` -> `reminder:<act>` -> `goal:<category>`
- **Storage:** Persisted to `data/memory_store/memory_graph.json`.

### 5. Routine Worker (`backend/assistant/memory/routines.py`)
- **Status:** IMPLEMENTED AND VERIFIED.
- **Evidence:** Subscribes to `MemoryUnderstoodEvent` and raw conversation events. Extracts recurring days (`mon-sun`), 24-hour time (`17:30`), and upserts into `data/routines.json`.

### 6. Place Worker (`backend/navigation/place_worker.py`)
- **Status:** IMPLEMENTED AND VERIFIED.
- **Evidence:** Subscribes to `MemoryUnderstoodEvent`. If user says "Save this as my gym" while GPS is active, extracts current coordinates and writes to `data/personal_places.json`.

### 7. Semantic Vector Retrieval (`backend/assistant/memory/vector_index.py`, `embeddings.py`)
- **Status:** IMPLEMENTED AND VERIFIED.
- **Evidence:** `VectorIndex` stores embeddings in `data/memory_store/semantic.npy` (NumPy float32) and metadata in `semantic.meta.json`. Rebuilt into FAISS `IndexFlatIP` if FAISS is installed, otherwise executes a fast vectorized NumPy matrix dot-product.
- **Embedder:** `Embedder` uses `sentence-transformers` (`all-MiniLM-L6-v2`) locally or `HashEmbedder` (zero RAM overhead).

---

## 3. Answers to the 10 Specific Audit Questions

### Q1: What is actually implemented?
- Full `MemoryObject` canonical data model.
- Multilingual deterministic memory understanding (English, Hindi, Telugu, Hinglish).
- Asynchronous `EventDispatcher` and worker registration.
- Versioned lifecycle management (`canonical_memories.json`).
- Adjacency graph linking routines, places, and reminders (`memory_graph.json`).
- Routine extraction and storage (`routines.json`).
- Personal place extraction and storage (`personal_places.json`).
- Local semantic vector search (`semantic.npy` + `semantic.meta.json`).
- Companion reminder evaluation loop (`run_reminder_loop`).

### Q2: What is only documented?
- Full calendar sync (Google Calendar / CalDAV) is defined as a registry type (`calendar`), but external synchronization adapters are not implemented.
- Automatic background profile consolidation via LLM is gated by `MEMORY_EXTRACTION=true` (defaults to true, but relies on occasional turn cadence).

### Q3: What is tested?
- `tests/test_memory_understanding.py`: Tests Telugu/Hindi routine understanding, personal place extraction, and confidence gating.
- `tests/test_memory_lifecycle_graph.py`: Tests CREATE, UPDATE, MERGE, ARCHIVE, DELETE lifecycle, and graph edge formation.
- `tests/test_routine_worker.py`: Tests routine frequency and day parsing.
- `tests/test_place_worker.py`: Tests GPS coordinate capture.
- `tests/test_reminder_worker.py`: Tests reminder time evaluation against travel buffer.

### Q4: What is missing for natural human-like contextual recall?
- **Temporal Decay Weighting:** Memories are currently retrieved by raw cosine similarity (`MEMORY_MIN_SIMILARITY = 0.30`). There is no time-decay curve prioritizing recent events over events from 6 months ago.
- **Cross-Lingual Embedding Alignment:** When using `all-MiniLM-L6-v2`, Telugu text embeddings are less dense in vector space than English embeddings. A multilingual model (such as `paraphrase-multilingual-MiniLM-L12-v2`) provides significantly better Telugu/Hindi semantic matching.

### Q5: Can the memory system operate without the Next.js frontend?
**Yes, 100%.** The memory system has zero ties to Next.js. It executes entirely in background threads inside Python triggered by `publish_conversation_finished()`.

### Q6: Can multiple devices access the same memory?
- **Within a single backend instance:** Yes. Multiple clients (e.g. Flutter phone and web dashboard) connecting to the same backend share the identical in-memory singletons and file storage.
- **Across multiple backend instances (Horizontally Scaled):** No. The flat JSON files and in-memory locks do not support distributed write concurrency. For one personal user, this is a non-issue.

### Q7: Which components can remain unchanged during Flutter migration?
**All of them.** `schema.py`, `understanding.py`, `canonical_worker.py`, `lifecycle.py`, `graph.py`, `routines.py`, `vector_index.py`, `engine.py`, `personal_places.py` remain **100% untouched**.

### Q8: Which components require mobile-specific modifications?
None on the backend. On the Flutter client side, you only need:
1. Triggering turn completion by closing or signaling turns over `/ws/chat`.
2. (Optional) A Flutter settings UI allowing the user to view, edit, or delete memories and saved places.

### Q9: What data must be persisted across backend restarts?
The entire contents of `DATA_DIR` (`data/`):
- `data/memory_store/canonical_memories.json`
- `data/memory_store/memory_graph.json`
- `data/memory_store/semantic.npy`
- `data/memory_store/semantic.meta.json`
- `data/memory_store/profile.json`
- `data/memory_store/episodes.json`
- `data/personal_places.json`
- `data/routines.json`
- `data/gemini_model_registry.json`

### Q10: Are any JSON stores unsafe for concurrent access or unsuitable for cloud deployment?
- **Within a single process:** They are **completely safe**. Every store uses `threading.Lock` and atomic replacement (`tempfile.mkstemp` + `os.replace`).
- **Cloud Deployment Caveat:** If deployed on container platforms with ephemeral disks (Render Free, standard Cloud Run), the `data/` directory will be wiped every time the container restarts or deploys. A persistent volume mount or persistent VM is mandatory.
