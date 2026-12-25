# Memory architecture audit

Scope: current workspace source inspection and local regression tests. No memory behavior was changed during this audit. This is not proof of live browser recall.

## Architecture

The compatibility facade `memory/store.py` calls the singleton MemoryEngine. `record_exchange` synchronously updates working turns and relationship state and queues expensive work on a bounded 256-job worker. The worker indexes conversations, detects emotion, touches projects and periodically consolidates recent turns. Consolidation can use Gemini: memory is not entirely API-free. Embeddings use local sentence-transformers or hashing; Docker compose selects hashing.

The event subsystem separately routes ConversationFinishedEvent through memory understanding into MemoryUnderstoodEvent. Canonical, routine and place workers consume those objects. Canonical persistence and graph writes precede a call intended to index canonical memories.

## Persistence

Default MEMORY_DIR is DATA_DIR/memory_store. Docker DATA_DIR=/app/data is mounted from D:/Bluye/data. JSON files include working, profile, projects, episodes, emotions, relationship, canonical_memories and memory_graph; semantic vectors use semantic.npy and semantic.meta.json. Routine/place persistence is maintained separately. JSONStore uses UTF-8, per-instance locking, temporary files and os.replace. Save exceptions are swallowed. Locks are not cross-process locks. Canonical delete marks a record inactive and retains history, including previous payloads; it is not physical erasure.

## Recall

Gemini prompt building calls store.format_memory_context. Engine builds relationship, personal profile when recall/personal cues match, active/mentioned projects, relevant index hits, recent milestones for personal recall, emotional state and working state. Default context budget is 2600 characters; top-k is 6. Normal minimum similarity is .30, explicit recall .05. Importance and similarity rank results. Whole blocks that exceed remaining budget are skipped. The index must already be initialized by the worker or semantic recall is skipped.

Defaults: working turns 24, consolidation every 20 exchanges, important episode threshold 6, vector cap 5000. Canonical history has no pruning in the inspected lifecycle store.

## Demonstrated integration problems

1. Routine worker references missing config.MEMORY_ROUTINE_CONFIDENCE_THRESHOLD. Two targeted tests fail with AttributeError.
2. Place worker references missing config.MEMORY_PLACE_CONFIDENCE_THRESHOLD. One targeted test fails with AttributeError.
3. Canonical worker calls MemoryEngine.record_canonical_memories, absent from the inspected engine. Canonical/graph files may already have been written when this raises, leaving indexing incomplete. Worker catches errors at debug level.
4. Docker hashing embeddings are token hashing, not semantic multilingual embeddings. Cross-language paraphrase recall cannot be assumed.
5. Canonical records are not directly read by the inspected build_context; the missing index bridge therefore matters for recall.
6. Queues can drop work at capacity; worker exceptions are logged at debug. Successful spoken replies do not prove memory writes completed.

## Verification

Combined expansion + memory understanding + lifecycle/graph run: 30 passed, 3 failed, 4 subtests passed. Failures are the missing routine/place configuration attributes. New realtime expansion alone: 16 passed. Full suite initially failed collection without backend on PYTHONPATH; rerun with explicit PYTHONPATH is recorded separately in the conversation.

## Realtime changes, separate from memory

Latest work edited realtime/query.py, realtime/manager.py and added tests/test_realtime_expansion.py. A wrapper extends existing detection and adds movie question/title patterns; clear educational/conversational queries skip the Gemini classifier. Ambiguous cases retain that classifier. Providers, cache, validation, frontend and reactions were not edited by this keyword task. Coverage remains incomplete: ambiguous how-is-title queries, full requested keyword combinations and fallback-specific tests remain outstanding. Source text displayed through PowerShell can show mojibake; that alone does not establish corrupt UTF-8 bytes.

## Recommended repairs

Restore the canonical indexing bridge and explicit confidence configuration with end-to-end tests covering event -> file -> recall. Centralize thresholds with registry specifications. Make failed writes observable. Define deletion across canonical history, graph, legacy stores and vector index. Add multilingual paraphrase recall tests before selecting a semantic embedder. Do not treat schema/type support as evidence every type is extracted and recalled end-to-end.
