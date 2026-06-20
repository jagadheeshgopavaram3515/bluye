"""
Pluggable embedding backend (Layer 7 foundation).

Selection order for MEMORY_EMBED_BACKEND="auto":
  1. sentence-transformers  — local, free, fast; all-MiniLM-L6-v2 (preferred)
  2. hashing                 — deterministic offline fallback, ALWAYS works

Memory embeddings are deliberately LOCAL-only: no network, no API key, no
per-turn cost. Gemini is used for conversation generation only, never for
embeddings. All vectors are L2-normalized, so a dot product == cosine
similarity. The whole backend runs inside the background memory worker thread,
so a slow first call (model load) never blocks a conversation turn.
"""
from __future__ import annotations

import hashlib
import re
import threading

import numpy as np

from assistant import config
from assistant.core.log import get

log = get("memory.embed")

_WORD = re.compile(r"[\wऀ-ॿఀ-౿]+", re.UNICODE)
_lock = threading.Lock()
_singleton = None


def _normalize(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (m / n).astype(np.float32)


class _HashingEmbedder:
    """Signed feature-hashing bag-of-words. Not semantic, but never fails and
    is still a strict upgrade over raw token-count cosine (fixed dim, hashed,
    normalized) so retrieval degrades gracefully when no real model is present."""
    name = "hash"
    dim = 256

    def encode(self, texts) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            for tok in _WORD.findall((t or "").lower()):
                h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
                out[i, h % self.dim] += 1.0 if (h >> 8) & 1 else -1.0
        return _normalize(out)


class _STEmbedder:
    name = "sentence-transformers"

    def __init__(self):
        from sentence_transformers import SentenceTransformer
        self._m = SentenceTransformer(config.MEMORY_EMBED_MODEL_ST)
        self.dim = int(self._m.get_sentence_embedding_dimension())

    def encode(self, texts) -> np.ndarray:
        v = self._m.encode(list(texts), normalize_embeddings=True,
                           convert_to_numpy=True)
        return v.astype(np.float32)


def _build(backend: str):
    # Local-only chain: sentence-transformers (semantic) → hash (always works).
    # Gemini embeddings are intentionally not an option here.
    order = ["sentence-transformers", "hash"] if backend == "auto" else [backend]
    for name in order:
        try:
            if name == "sentence-transformers":
                e = _STEmbedder()
            else:
                e = _HashingEmbedder()
            log.info("embedding backend = %s (dim=%d)", e.name, e.dim)
            return e
        except Exception:
            log.info("embedding backend %s unavailable, trying next", name, exc_info=True)
    log.info("falling back to hashing embedder")
    return _HashingEmbedder()


def get_embedder():
    """Process-wide singleton embedder (built lazily on first use)."""
    global _singleton
    if _singleton is None:
        with _lock:
            if _singleton is None:
                _singleton = _build(config.MEMORY_EMBED_BACKEND)
    return _singleton
