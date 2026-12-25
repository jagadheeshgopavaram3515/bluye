"""Canonical memory worker.

Consumes MemoryUnderstoodEvent after the turn is complete, then performs
lifecycle persistence, graph updates, and semantic indexing off the dispatcher
thread. This keeps the event bus responsive while preserving the protected
conversation pipeline.
"""
from __future__ import annotations

import queue
import threading

from assistant.core.log import get
from assistant.events.dispatcher import Priority, get_dispatcher
from assistant.events.events import MemoryUnderstoodEvent
from assistant.memory import registry
from assistant.memory.graph import MemoryGraph
from assistant.memory.lifecycle import CanonicalMemoryStore

log = get("memory.canonical")

_STOP = object()


class CanonicalMemoryWorker:
    def __init__(self):
        self._jobs: "queue.Queue" = queue.Queue(maxsize=256)
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._store = CanonicalMemoryStore()
        self._graph = MemoryGraph()

    def enqueue(self, event: MemoryUnderstoodEvent) -> None:
        self._ensure_started()
        try:
            self._jobs.put_nowait(event)
        except queue.Full:
            log.info("canonical memory queue full; dropping %d memories", len(event.memories))

    def flush(self, timeout: float = 2.0) -> None:
        if self._thread is None:
            return
        try:
            self._jobs.put(("stop",), timeout=max(0.1, timeout / 2))
            self._thread.join(timeout=max(0.1, timeout))
        except Exception:
            log.debug("canonical worker flush failed", exc_info=True)

    def _ensure_started(self) -> None:
        if self._thread is not None:
            return
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(
                    target=self._run, name="CanonicalMemoryWorker", daemon=True)
                self._thread.start()

    def _run(self) -> None:
        log.info("canonical memory worker started")
        while True:
            job = self._jobs.get()
            try:
                if job is _STOP or (isinstance(job, tuple) and job[0] == "stop"):
                    return
                self._process(job)
            except Exception:
                log.debug("canonical memory job failed", exc_info=True)
            finally:
                self._jobs.task_done()

    def _process(self, event: MemoryUnderstoodEvent) -> None:
        canonical = []
        for memory in event.memories:
            spec = registry.get_spec(memory.type)
            if spec is None:
                continue
            if memory.confidence < spec.min_confidence:
                continue
            self._store.apply(memory)
            self._graph.update_from(memory)
            canonical.append(memory)
        if canonical:
            from assistant.memory.engine import get_engine
            get_engine().record_canonical_memories(
                canonical,
                original_text=event.conversation.user_text or "",
                turn_id=event.conversation.turn_id,
            )


_worker: CanonicalMemoryWorker | None = None
_worker_lock = threading.Lock()


def get_worker() -> CanonicalMemoryWorker:
    global _worker
    if _worker is None:
        with _worker_lock:
            if _worker is None:
                _worker = CanonicalMemoryWorker()
    return _worker


def handle(event: MemoryUnderstoodEvent) -> None:
    get_worker().enqueue(event)


def register(dispatcher=None) -> None:
    (dispatcher or get_dispatcher()).subscribe(
        MemoryUnderstoodEvent, handle,
        priority=Priority.HIGH, name="canonical_memory_worker")
