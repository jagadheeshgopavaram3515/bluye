"""Central registry for canonical memory types.

Workers use this registry to declare the memory types they understand. The
registry is static and tiny by design: no database, no discovery loop, no runtime
plugin loading on a Raspberry Pi.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MemoryTypeSpec:
    type: str
    stable_key_field: str
    min_confidence: float
    default_importance: int


_SPECS = {
    "routine": MemoryTypeSpec("routine", "activity", 0.70, 6),
    "personal_place": MemoryTypeSpec("personal_place", "slot", 0.75, 7),
    "reminder": MemoryTypeSpec("reminder", "title", 0.70, 6),
    "goal": MemoryTypeSpec("goal", "goal", 0.65, 7),
    "project": MemoryTypeSpec("project", "project_name", 0.65, 7),
    "preference": MemoryTypeSpec("preference", "name", 0.60, 5),
    "identity": MemoryTypeSpec("identity", "name", 0.80, 8),
    "relationship": MemoryTypeSpec("relationship", "name", 0.70, 7),
    "skill": MemoryTypeSpec("skill", "name", 0.65, 6),
    "habit": MemoryTypeSpec("habit", "activity", 0.65, 6),
    "profile": MemoryTypeSpec("profile", "field", 0.70, 6),
    "emotion": MemoryTypeSpec("emotion", "emotion", 0.60, 5),
    "episode": MemoryTypeSpec("episode", "summary", 0.65, 7),
    "calendar": MemoryTypeSpec("calendar", "title", 0.70, 6),
}


def supported_types() -> set[str]:
    return set(_SPECS)


def get_spec(memory_type: str) -> MemoryTypeSpec | None:
    return _SPECS.get(memory_type)


def is_supported(memory_type: str) -> bool:
    return memory_type in _SPECS


def stable_key(memory_type: str, payload: dict) -> str:
    spec = get_spec(memory_type)
    field = spec.stable_key_field if spec else "id"
    value = str((payload or {}).get(field) or (payload or {}).get("name") or "").strip().lower()
    if not value:
        value = str((payload or {}).get("original_text") or "unknown").strip().lower()[:80]
    value = "_".join(value.split())
    return f"{memory_type}:{value or 'unknown'}"
