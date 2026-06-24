"""
Shared API runtime singletons (ADDITIVE).

One BeastState and one set of lazily-built clients, shared by BOTH the /chat REST
endpoint and the /ws/chat WebSocket — so beast mode is consistent across them and
we never open more than one GeminiClient. None of this touches the frozen voice
engine; it only *reuses* GeminiClient (streaming brain) and GeminiAudioSTT.
"""
from __future__ import annotations

import threading

from api import bridge, trace

# Shared beast-mode flag (server-side, NOT an LLM decision).
beast = bridge.BeastState()

_client = None
_client_lock = threading.Lock()
_stt = None
_stt_lock = threading.Lock()


def get_gemini_client():
    """One shared GeminiClient (the streaming conversation brain). Lazy."""
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                from assistant.llm.gemini import GeminiClient
                with trace.init_timer("GeminiClient"):
                    _client = GeminiClient()
    return _client


def get_audio_stt():
    """One shared Gemini audio STT (great for Telugu/Hindi). Lazy.

    Returns None if the SDK's audio types are unavailable, so callers fall back
    to text input gracefully.
    """
    global _stt
    if _stt is None:
        with _stt_lock:
            if _stt is None:
                from assistant.stt.cloud import GeminiAudioSTT
                with trace.init_timer("GeminiAudioSTT"):
                    _stt = GeminiAudioSTT()
    return _stt
