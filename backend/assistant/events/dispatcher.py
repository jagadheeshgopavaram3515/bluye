"""EventDispatcher — the background-intelligence bus (Bluye V2).

Design constraints (Raspberry Pi 5, zero conversation-latency):
  * publish() is non-blocking and NEVER raises into the caller — it just drops
    the event on a bounded queue (put_nowait). The hot path pays microseconds.
  * A single daemon thread consumes events, blocking on queue.get() while idle
    (0% CPU when there's nothing to do — no polling, no busy-wait).
  * Workers are dispatched sequentially in priority order, each wrapped so a
    crash is isolated: it can never affect the turn, the assistant, or the other
    workers. This spreads background work over time instead of spiking all CPU.
  * The queue is bounded; if a flood ever fills it, new events are dropped with
    a warning rather than blocking or growing memory without limit.

Workers subscribe to concrete event *types*. They communicate only through
events — never by calling each other directly.
"""
from __future__ import annotations

import enum
import queue
import threading
from collections import defaultdict
from typing import Callable

from assistant.core.log import get

log = get("events")


class Priority(enum.IntEnum):
    """Lower value = runs earlier. HIGH work should be cheap; LOW work yields."""

    HIGH = 0
    MEDIUM = 1
    LOW = 2


_STOP = object()  # sentinel to unblock the worker thread on shutdown


class EventDispatcher:
    def __init__(self, *, max_queue: int = 512) -> None:
        self._queue: "queue.Queue" = queue.Queue(maxsize=max_queue)
        # event_type -> list of (priority, name, handler), kept sorted by priority
        self._subs: dict[type, list[tuple[int, str, Callable]]] = defaultdict(list)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._started = False

    # ---- registration -------------------------------------------------------
    def subscribe(
        self,
        event_type: type,
        handler: Callable[[object], None],
        *,
        priority: Priority = Priority.MEDIUM,
        name: str | None = None,
    ) -> None:
        """Register a worker for one event type. Idempotent per (type, name)."""
        wname = name or getattr(handler, "__name__", repr(handler))
        with self._lock:
            subs = self._subs[event_type]
            if any(n == wname for _, n, _ in subs):
                return
            subs.append((int(priority), wname, handler))
            subs.sort(key=lambda t: t[0])
        log.info("worker registered: %s -> %s (priority=%s)",
                 event_type.__name__, wname, Priority(priority).name)

    # ---- publish (HOT PATH — must never block or raise) ----------------------
    def publish(self, event: object) -> None:
        try:
            self._queue.put_nowait(event)
        except queue.Full:
            log.warning("event queue full — dropping %s", type(event).__name__)
        except Exception as exc:  # noqa: BLE001 — never propagate into the turn
            log.warning("publish failed for %s: %s", type(event).__name__, exc)

    # ---- lifecycle ----------------------------------------------------------
    def start(self) -> None:
        with self._lock:
            if self._started:
                return
            self._started = True
            self._thread = threading.Thread(
                target=self._run, name="EventDispatcher", daemon=True)
            self._thread.start()
        log.info("EventDispatcher started")

    def stop(self, timeout: float = 2.0) -> None:
        if not self._started:
            return
        self._queue.put(_STOP)
        if self._thread:
            self._thread.join(timeout=timeout)
        self._started = False

    # ---- worker loop --------------------------------------------------------
    def _run(self) -> None:
        while True:
            event = self._queue.get()  # blocks — 0% CPU while idle
            try:
                if event is _STOP:
                    return
                self._dispatch(event)
            except Exception as exc:  # noqa: BLE001 — loop must survive anything
                log.warning("dispatch loop error: %s", exc)
            finally:
                self._queue.task_done()

    def _dispatch(self, event: object) -> None:
        with self._lock:
            handlers = list(self._subs.get(type(event), ()))
        for _prio, name, handler in handlers:
            try:
                handler(event)  # FAILURE ISOLATION: one worker crash stays here
            except Exception as exc:  # noqa: BLE001
                log.warning("worker %r failed on %s: %s",
                            name, type(event).__name__, exc)


_dispatcher: EventDispatcher | None = None
_dispatcher_lock = threading.Lock()


def get_dispatcher() -> EventDispatcher:
    """Process-wide singleton dispatcher."""
    global _dispatcher
    if _dispatcher is None:
        with _dispatcher_lock:
            if _dispatcher is None:
                _dispatcher = EventDispatcher()
    return _dispatcher
