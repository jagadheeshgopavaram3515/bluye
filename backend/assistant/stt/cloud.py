"""
Cloud STT for conversational requests (Phase 1).

Whisper remains the command + fallback engine. For *conversational* finals
(stories, explanations, long chats), we optionally re-transcribe the captured
audio with Gemini's multimodal audio for higher accuracy, then dispatch that
text instead of Whisper's. Any failure/timeout → keep the Whisper transcript.

This deliberately reuses the existing GOOGLE_API_KEY. Note: each conversational
turn then costs one extra Gemini call, so it is OFF by default (HYBRID_STT) to
avoid reigniting rate limits — flip it on when quota allows.
"""
from __future__ import annotations

import io
import queue
import re
import threading
import time
import wave

import numpy as np

from assistant import config
from assistant.core.log import get

log = get("stt.cloud")

# Deterministic local commands → Whisper only (never sent to the cloud).
_COMMAND_RE = re.compile(
    r"\b(time|date|open|close|search|play|volume|mute|unmute|sleep|wake|"
    r"remind|reminder|timer|alarm|stop|cancel|pause|resume|quit|exit)\b",
    re.I,
)


def looks_like_command(text: str) -> bool:
    """True for short deterministic commands that should stay on Whisper."""
    t = (text or "").strip()
    if not t:
        return False
    if _COMMAND_RE.search(t):
        return True
    return len(t.split()) <= 2          # very short utterances are command-like


def _encode_wav(audio: np.ndarray, sample_rate: int = config.STT_SAMPLE_RATE) -> bytes:
    pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    return buf.getvalue()


class GeminiAudioSTT:
    """Transcribe audio via Gemini multimodal. Best-effort: returns None on any
    failure/timeout so the caller falls back to Whisper."""

    def __init__(self):
        from google import genai
        from assistant.llm.gemini_keys import GEMINI_API_CLIENT
        self._client = GEMINI_API_CLIENT
        try:
            from google.genai import types
            self._types = types
        except Exception:
            self._types = None
        self.model = config.HYBRID_STT_MODEL
        self._slots = threading.BoundedSemaphore(4)

    def transcribe(self, audio: np.ndarray) -> str | None:
        if self._types is None:
            return None
        timeout_s = float(config.HYBRID_STT_TIMEOUT_S)
        if not self._slots.acquire(blocking=False):
            log.warning("cloud STT capacity reached — skipping hung slots")
            return None
        out: queue.Queue = queue.Queue(maxsize=1)
        expired = threading.Event()

        def _worker() -> None:
            try:
                res = self._transcribe_blocking(audio, deadline=time.monotonic() + timeout_s)
                if not expired.is_set():
                    out.put((True, res))
            except Exception as exc:
                if not expired.is_set():
                    out.put((False, exc))
            finally:
                self._slots.release()

        threading.Thread(target=_worker, daemon=True, name="CloudSTT").start()
        try:
            ok, val = out.get(timeout=timeout_s)
            if not ok:
                log.debug("cloud STT error — Whisper fallback", exc_info=val)
                return None
            return val
        except queue.Empty:
            expired.set()
            log.warning("cloud STT > %.1fs — timed out cleanly", timeout_s)
            return None
        except Exception:
            log.debug("cloud STT error — Whisper fallback", exc_info=True)
            return None

    def _transcribe_blocking(self, audio: np.ndarray, deadline: float | None = None) -> str | None:
        from assistant.llm.gemini_registry import GEMINI_REGISTRY

        wav = _encode_wav(audio)
        candidates: list[str] = []
        for m in [self.model, GEMINI_REGISTRY.get_primary_model(), *GEMINI_REGISTRY.get_fallback_models()]:
            if m and m not in candidates:
                candidates.append(m)

        prompt = (
            "Transcribe this audio verbatim in its original language "
            "(English, Hindi, Telugu, or a mix). If there is no clearly "
            "intelligible human speech, output an empty string; never infer "
            "words from silence, room noise, music, or background sounds. "
            "Output ONLY the transcript "
            "text — no quotes, labels, or commentary."
        )
        last_exc: Exception | None = None
        for model_id in candidates:
            remaining_s = (deadline - time.monotonic()) if deadline is not None else float(config.HYBRID_STT_TIMEOUT_S)
            if remaining_s <= 0.05:
                break
            attempt_ms = max(2000, min(15000, int(remaining_s * 1000)))
            gen_config: dict = {"http_options": {"timeout": attempt_ms, "retry_options": {"attempts": 1}}}
            if config.HYBRID_STT_THINKING_LEVEL and model_id.startswith("gemini-3"):
                gen_config["thinking_config"] = {"thinking_level": config.HYBRID_STT_THINKING_LEVEL}
            try:
                resp = self._client.models.generate_content(
                    model=model_id,
                    contents=[
                        self._types.Part.from_bytes(data=wav, mime_type="audio/wav"),
                        prompt,
                    ],
                    config=gen_config,
                )
                text = (getattr(resp, "text", "") or "").strip()
                return text or None
            except Exception as exc:
                last_exc = exc
                log.warning("cloud STT model %s failed (%s); trying next fallback", model_id, exc)
        if last_exc is not None:
            raise last_exc
        return None
