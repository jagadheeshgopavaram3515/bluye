"""Small route profiling helper used by debug/audit endpoints."""
from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Iterator


class RouteTimer:
    def __init__(self) -> None:
        self._t0 = time.perf_counter()
        self.rows: list[dict] = []

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            end = time.perf_counter()
            self.rows.append({
                "stage": name,
                "start_ms": round((start - self._t0) * 1000.0, 3),
                "end_ms": round((end - self._t0) * 1000.0, 3),
                "duration_ms": round((end - start) * 1000.0, 3),
            })

    def mark(self, name: str, duration_ms: float = 0.0) -> None:
        now = time.perf_counter()
        rel = round((now - self._t0) * 1000.0, 3)
        self.rows.append({
            "stage": name,
            "start_ms": rel,
            "end_ms": rel,
            "duration_ms": round(duration_ms, 3),
        })

    def summary(self) -> list[dict]:
        return list(self.rows)
