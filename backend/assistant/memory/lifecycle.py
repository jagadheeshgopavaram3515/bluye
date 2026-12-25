"""Canonical memory lifecycle persistence.

This store is additive: it does not replace routines.json, personal_places.json,
profile.json, or the semantic index. It records canonical MemoryObjects and their
version history so future workers can reason about update/merge/archive/delete
without reparsing language.
"""
from __future__ import annotations

import os

from assistant import config
from assistant.memory import registry
from assistant.memory.schema import JSONStore, MemoryObject, now_ts

_ACTIONS = {"create", "update", "merge", "archive", "delete", "restore", "deactivate"}
_ACTION_ALIASES = {"set": "update", "new": "update", "changed": "update"}


def _path() -> str:
    return os.path.join(config.MEMORY_DIR, "canonical_memories.json")


class CanonicalMemoryStore:
    def __init__(self, path: str | None = None):
        self.store = JSONStore(path or _path(), {"version": 1, "records": {}, "history": []})

    def apply(self, memory: MemoryObject) -> dict:
        key = registry.stable_key(memory.type, memory.payload)
        action = str((memory.payload or {}).get("action") or "create").lower()
        action = _ACTION_ALIASES.get(action, action)
        if action not in _ACTIONS:
            action = "create"
        now = now_ts()

        def mutate(data: dict) -> None:
            records = data.setdefault("records", {})
            history = data.setdefault("history", [])
            previous = records.get(key)
            active = action not in {"archive", "delete", "deactivate"}
            if action == "restore":
                active = True
            if action == "merge" and previous:
                payload = dict(previous.get("payload") or {})
                payload.update(memory.payload or {})
            else:
                payload = dict(memory.payload or {})
            version = int((previous or {}).get("version", 0)) + 1
            record = {
                "key": key,
                "id": memory.id,
                "type": memory.type,
                "language": memory.language,
                "confidence": memory.confidence,
                "importance": memory.importance,
                "source": memory.source,
                "active": active,
                "action": action,
                "version": version,
                "created_at": (previous or {}).get("created_at", memory.created_at),
                "updated_at": now,
                "payload": payload,
            }
            records[key] = record
            history.append({
                "key": key,
                "memory_id": memory.id,
                "type": memory.type,
                "action": action,
                "version": version,
                "active": active,
                "timestamp": now,
                "previous": previous,
                "record": record,
            })

        data = self.store.update(mutate)
        return data["records"][key]

    def get(self, key: str) -> dict | None:
        return (self.store.load().get("records") or {}).get(key)

    def all(self) -> dict:
        return self.store.load().get("records") or {}
