"""Lightweight canonical memory graph.

The graph stores relationships between canonical memory keys only. It is JSON
backed, compact, and updated from a background worker after the turn is done.
"""
from __future__ import annotations

import os

from assistant import config
from assistant.memory import registry
from assistant.memory.schema import JSONStore, MemoryObject, now_ts


def _path() -> str:
    return os.path.join(config.MEMORY_DIR, "memory_graph.json")


class MemoryGraph:
    def __init__(self, path: str | None = None):
        self.store = JSONStore(path or _path(), {"version": 1, "nodes": {}, "edges": []})

    def update_from(self, memory: MemoryObject) -> dict:
        key = registry.stable_key(memory.type, memory.payload)
        now = now_ts()
        payload = memory.payload or {}

        def add_edge(data: dict, src: str, dst: str, rel: str) -> None:
            edges = data.setdefault("edges", [])
            edge = {"from": src, "to": dst, "relationship": rel}
            if not any(e.get("from") == src and e.get("to") == dst and e.get("relationship") == rel
                       for e in edges):
                edge["created_at"] = now
                edges.append(edge)

        def mutate(data: dict) -> None:
            nodes = data.setdefault("nodes", {})
            action = str(payload.get("action") or "create").lower()
            nodes[key] = {
                "key": key,
                "type": memory.type,
                "active": action not in {"archive", "delete", "deactivate"},
                "updated_at": now,
                "label": _label(memory),
            }

            if memory.type == "routine":
                activity = str(payload.get("activity") or "").strip().lower()
                if activity:
                    place_key = f"personal_place:{activity}"
                    reminder_key = f"reminder:{activity}"
                    add_edge(data, key, reminder_key, "drives")
                    add_edge(data, key, place_key, "uses_destination")
                    if activity == "gym":
                        add_edge(data, key, "goal:fitness", "supports")
                        add_edge(data, "goal:fitness", "profile:health", "belongs_to")
            elif memory.type == "personal_place":
                slot = str(payload.get("slot") or "").strip().lower()
                if slot:
                    routine_key = f"routine:{slot}"
                    add_edge(data, routine_key, key, "uses_destination")
                    add_edge(data, key, f"navigation:{slot}", "syncs_to")
                    add_edge(data, key, f"reminder:{slot}", "updates_travel_time")
            elif memory.type == "goal":
                name = str(payload.get("goal") or payload.get("name") or "").strip().lower()
                if name and "fitness" in name:
                    add_edge(data, "routine:gym", key, "supports")

        data = self.store.update(mutate)
        return data["nodes"][key]

    def load(self) -> dict:
        return self.store.load()


def _label(memory: MemoryObject) -> str:
    payload = memory.payload or {}
    for field in ("activity", "slot", "goal", "project_name", "name", "title", "summary"):
        if payload.get(field):
            return str(payload[field])
    return memory.type
