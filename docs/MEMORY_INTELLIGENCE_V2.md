# Bluye Memory Intelligence V2

## Updated Architecture

Conversation -> STT -> Gemini -> TTS starts immediately -> ConversationFinishedEvent
-> EventDispatcher -> Memory Understanding -> MemoryUnderstoodEvent
-> Canonical Memory Worker / existing workers
-> JSON / FAISS / profile / projects / episodes / navigation.

The hot path is unchanged. Memory understanding runs only after
ConversationFinishedEvent and performs no LLM, translation, embedding, network
call, or polling.

## Canonical Memory Object Schema

```json
{
  "id": "cm_xxx",
  "type": "routine|personal_place|profile|preference|relationship|goal|project|habit|skill|life_event|reminder|emotion|identity|episode|calendar",
  "language": "en|hi|te|hinglish|mixed",
  "confidence": 0.0,
  "importance": 0,
  "source": "conversation",
  "created_at": 0.0,
  "updated_at": 0.0,
  "payload": {}
}
```

Workers gate writes by confidence. Low-confidence personal facts are ignored
instead of silently stored.

## Worker Interaction

ConversationFinishedEvent -> memory_understanding worker -> MemoryUnderstoodEvent
-> canonical_memory_worker -> lifecycle store / graph store / async semantic index
-> routine_worker / place_worker / future profile/project/reminder workers.

Workers consume `MemoryObject.type`, `confidence`, and `payload`. Their previous
raw-text handlers remain as compatibility shims, but production event-bus
registration uses canonical objects.

## Registry

Supported types live in `assistant.memory.registry`: routine, personal_place,
reminder, goal, project, preference, identity, relationship, skill, habit,
profile, emotion, episode, and calendar.

Workers filter only the memory types they own. The canonical worker ignores
unsupported types.

## Lifecycle

CREATE, UPDATE, MERGE, DEACTIVATE, ARCHIVE, DELETE, and RESTORE are represented
by `payload.action` plus the memory type's stable key, such as routine activity
or personal place slot. Existing stores already upsert one record per key, so
new canonical writes do not create duplicates.

`canonical_memories.json` records the current canonical state and append-only
version history. Existing files remain authoritative for their current systems.

## Memory Graph

The canonical key links related systems:

routine:gym -> personal_place:gym -> navigation:gym

routine:gym -> reminder:gym -> goal:fitness -> profile:health

Graph updates are stored in `memory_graph.json` by the canonical memory worker
after `MemoryUnderstoodEvent`.

## Cross-Language Retrieval

Store the original text, canonical object, and one multilingual semantic entry.
Do not create translated copies. Canonical memories are queued to the existing
memory worker and indexed in the existing semantic index as `canonical_memory`
metadata, reusing the same embedding backend and FAISS/NumPy storage.

## Update Strategy

Phase 1 implemented: MemoryObject, MemoryUnderstoodEvent, deterministic Memory
Understanding Layer, and canonical routine/place worker consumption.

Phase 2 implemented: language detection remains local and lightweight; English,
Hindi, Telugu, Hinglish, and mixed-language routine/place statements normalize
into one canonical object shape. Time-less routines are captured canonically
without forcing routine storage to schedule them.

Phase 3 implemented: lifecycle history supports create, update, merge, archive,
delete, restore, and deactivate.

Phase 4 implemented as a lightweight graph foundation. Connected nodes are
persisted for routine/place/reminder/navigation/fitness relationships; direct
reminder/navigation synchronization remains routed through existing stores.

Phase 5 implemented for canonical memory indexing: original text plus canonical
object are queued to the existing semantic index with one embedding and no
translated copies.

Phase 6 implemented: supported memory types live in one central registry.

## Migration Plan

No manual migration is required. Existing `routines.json`,
`personal_places.json`, `profile.json`, `semantic.npy`, and
`semantic.meta.json` remain authoritative and continue working.

New canonical events write through existing store APIs and additive
`canonical_memories.json` / `memory_graph.json` files.

## Performance Impact

Before: STT -> Gemini -> TTS, then background memory workers.

After: STT -> Gemini -> TTS, then background memory understanding, canonical
worker, existing workers, and async indexing.

Perceived response latency: unchanged. Publish remains non-blocking. Lifecycle
and graph updates run in a daemon worker that blocks on `queue.get()` while idle.
Embeddings remain asynchronous in the existing memory worker.

## Raspberry Pi Resource Analysis

The upgrade adds small JSON files, transient dataclass objects, and one daemon
worker. There is no always-running LLM, no database, no translation service, no
duplicate embedding, no busy wait, no polling loop, and no duplicate vector
search.

## Risk Assessment

Primary risk is over-extraction in mixed-language text. Mitigation:
conservative routine/place cues, configurable confidence thresholds, central
registry filtering, and version history. Existing direct worker handlers and
stores are retained for backward compatibility and regression tests.
