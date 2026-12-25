"""Wire up and start the background-intelligence subsystem.

Called once at app startup. Registers every background worker with the singleton
dispatcher, then starts the dispatcher's daemon thread. Importing a worker here
is the ONLY place the event bus learns about workers — the dispatcher itself
stays generic and worker-agnostic.

Safe by construction: a failure registering/starting one worker is logged and
never prevents the app (or the other workers) from running.
"""
from __future__ import annotations

from assistant.core.log import get
from assistant.events.dispatcher import get_dispatcher

log = get("events")

_started = False


def start_background_intelligence() -> None:
    """Idempotent: register all workers and start the dispatcher once."""
    global _started
    if _started:
        return
    _started = True

    dispatcher = get_dispatcher()

    # ---- register workers (each isolated; one bad import can't stop the rest) --
    try:
        from assistant.memory import understanding
        understanding.register(dispatcher)
    except Exception as exc:  # noqa: BLE001
        log.warning("memory_understanding registration failed: %s", exc)

    try:
        from assistant.memory import canonical_worker
        canonical_worker.register(dispatcher)
    except Exception as exc:  # noqa: BLE001
        log.warning("canonical_memory_worker registration failed: %s", exc)

    try:
        from navigation import place_worker
        place_worker.register(dispatcher)
    except Exception as exc:  # noqa: BLE001
        log.warning("place_worker registration failed: %s", exc)

    try:
        from assistant.memory import routines
        routines.register(dispatcher)
    except Exception as exc:  # noqa: BLE001
        log.warning("routine_worker registration failed: %s", exc)

    dispatcher.start()
    log.info("background intelligence online")
