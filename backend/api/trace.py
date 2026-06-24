"""
Bluye Trace Mode — READ-ONLY observability layer (ADDITIVE, behavior-neutral).

Gated entirely by the BLUYE_TRACE env var. When it is unset/0 EVERY function in
this module short-circuits on a single boolean check, so there is zero behavioral
or measurable performance impact. When BLUYE_TRACE=1 it emits structured,
machine-readable, one-line-per-event logs from startup to shutdown.

This module changes NO business logic, prompts, Gemini behavior, VAD, STT, or
dashboard behavior. It only observes. Rollback = unset BLUYE_TRACE (or delete the
additive `trace.*` call sites and this file).

Log format (one line per event):
    [HH:MM:SS.mmm][TURN-XXXX][STAGE] key=value key=value
The [TURN-XXXX] segment is omitted for non-turn events (boot, init, summary).
"""
from __future__ import annotations

import os
import threading
import time
from datetime import datetime

_ENABLED = os.getenv("BLUYE_TRACE", "0").strip().lower() in ("1", "true", "yes", "on")

_lock = threading.Lock()
_t0 = time.monotonic()
_turn_seq = 0
_counters = {
    "frontend_connections": 0,
    "voice_turns": 0,
    "successful_turns": 0,
    "failed_turns": 0,
    "gemini_stt": 0,
    "gemini_llm": 0,
    "gemini_failures": 0,
}
_lat: dict[str, list[float]] = {"stt": [], "llm": [], "tts": [], "turn": []}


def enabled() -> bool:
    return _ENABLED


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def _kv(fields: dict) -> str:
    return " ".join(f"{k}={v}" for k, v in fields.items() if v is not None)


# Trace also writes to a FILE you can open in the IDE (next to bluye.log), since
# the server console isn't always visible. Override path with BLUYE_TRACE_FILE.
def _resolve_file() -> str:
    p = os.getenv("BLUYE_TRACE_FILE", "")
    if p:
        return p
    try:
        from assistant import config
        return os.path.join(config.DATA_DIR, "bluye-trace.log")
    except Exception:
        return "bluye-trace.log"


_FILE = _resolve_file() if _ENABLED else ""


def _emit(line: str) -> None:
    if not _ENABLED:
        return
    print(line, flush=True)
    if _FILE:
        try:
            with open(_FILE, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass


def log(stage: str, turn: str | None = None, **fields) -> None:
    """Emit one structured event line."""
    if not _ENABLED:
        return
    tid = f"[{turn}]" if turn else ""
    _emit(f"[{_ts()}]{tid}[{stage}] {_kv(fields)}".rstrip())


# ---- 1. startup boot audit --------------------------------------------------
def boot_audit() -> None:
    if not _ENABLED:
        return
    from assistant import config
    try:
        from dotenv import find_dotenv
        envfile = find_dotenv(usecwd=True) or "(none found)"
    except Exception:
        envfile = "(unknown)"
    key = (config.GOOGLE_API_KEY or "")[:8]
    _emit(f"[{_ts()}][BOOT]")
    for k, v in {
        "env_file": envfile,
        "GOOGLE_API_KEY": f"{key}...",
        "GEMINI_MODEL": config.GEMINI_MODEL,
        "HYBRID_STT_MODEL": config.HYBRID_STT_MODEL,
        "TTS_BACKEND": getattr(config, "TTS_BACKEND", "n/a"),
        "MEMORY_EMBED_BACKEND": getattr(config, "MEMORY_EMBED_BACKEND", "n/a"),
        "DATA_DIR": config.DATA_DIR,
        "STT_MODEL_SIZE": config.STT_MODEL_SIZE,
        "STT_DEVICE": config.STT_DEVICE,
        "STT_COMPUTE_TYPE": config.STT_COMPUTE_TYPE or "(auto)",
    }.items():
        _emit(f"[{_ts()}][BOOT] {k}={v}")


# ---- 2. service registration audit ------------------------------------------
def init(service: str, seconds: float | None = None) -> None:
    if not _ENABLED:
        return
    extra = f" startup={seconds:.3f}s" if seconds is not None else ""
    _emit(f"[{_ts()}][INIT] {service}{extra}")


class init_timer:
    """`with trace.init_timer('GeminiClient'): ...` → logs [INIT] + duration."""

    def __init__(self, service: str):
        self.service = service
        self.t0 = 0.0

    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        init(self.service, time.perf_counter() - self.t0)
        return False


# ---- 3. frontend connection audit -------------------------------------------
def frontend_connected(client_id: str, ip: str) -> None:
    if not _ENABLED:
        return
    with _lock:
        _counters["frontend_connections"] += 1
    log("FRONTEND CONNECTED", client_id=client_id, ip=ip, timestamp=_ts())


def frontend_disconnected(client_id: str) -> None:
    log("FRONTEND DISCONNECTED", client_id=client_id, timestamp=_ts())


# ---- 4. voice pipeline trace ------------------------------------------------
def new_turn() -> str:
    global _turn_seq
    with _lock:
        _turn_seq += 1
        _counters["voice_turns"] += 1
        return f"TURN-{_turn_seq:04d}"


def register_turn() -> None:
    """Count a frontend-owned turn without replacing its correlation id."""
    if not _ENABLED:
        return
    with _lock:
        _counters["voice_turns"] += 1


def mark_turn(success: bool, total_latency: float | None = None) -> None:
    if not _ENABLED:
        return
    with _lock:
        _counters["successful_turns" if success else "failed_turns"] += 1
        if total_latency is not None:
            _lat["turn"].append(total_latency)


def record_latency(name: str, seconds: float) -> None:
    if not _ENABLED:
        return
    with _lock:
        _lat.setdefault(name, []).append(seconds)


# ---- 5. Gemini API trace ----------------------------------------------------
def gemini(kind: str, model: str, endpoint: str, status, latency: float,
           turn: str | None = None) -> None:
    """kind = 'STT' | 'LLM'. status = HTTP code or 'ok'/'error'/'timeout'."""
    if not _ENABLED:
        return
    with _lock:
        if kind == "STT":
            _counters["gemini_stt"] += 1
        elif kind == "LLM":
            _counters["gemini_llm"] += 1
        if str(status) not in ("200", "ok", "OK"):
            _counters["gemini_failures"] += 1
    log("GEMINI", turn, kind=kind, model=model, endpoint=endpoint,
        status=status, latency=f"{latency:.2f}s")


# ---- 6. failure audit -------------------------------------------------------
def failure(kind: str, exc: BaseException, turn: str | None = None) -> None:
    if not _ENABLED:
        return
    log(f"{kind} FAILURE", turn, type=type(exc).__name__,
        message=str(exc)[:200].replace("\n", " "))


# ---- 7. session summary -----------------------------------------------------
def summary() -> None:
    if not _ENABLED:
        return
    up = time.monotonic() - _t0

    def avg(xs: list[float]) -> str:
        return f"{sum(xs) / len(xs):.2f}s" if xs else "n/a"

    with _lock:
        c = dict(_counters)
        lat = {k: list(v) for k, v in _lat.items()}
    _emit("[SESSION SUMMARY]")
    _emit(f"[SESSION SUMMARY] uptime={up:.1f}s")
    _emit(f"[SESSION SUMMARY] frontend_connections={c['frontend_connections']}")
    _emit(f"[SESSION SUMMARY] voice_turns={c['voice_turns']}")
    _emit(f"[SESSION SUMMARY] successful_turns={c['successful_turns']}")
    _emit(f"[SESSION SUMMARY] failed_turns={c['failed_turns']}")
    _emit(f"[SESSION SUMMARY] gemini_calls STT={c['gemini_stt']} LLM={c['gemini_llm']} failures={c['gemini_failures']}")
    _emit(f"[SESSION SUMMARY] avg_latency STT={avg(lat['stt'])} LLM={avg(lat['llm'])} TTS={avg(lat['tts'])} TURN={avg(lat['turn'])}")
