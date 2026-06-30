from __future__ import annotations

import threading
import time
from typing import Any

from assistant import config
from assistant.core.log import get


def _import_genai():
    try:
        from google import genai
        return genai
    except Exception as exc:
        raise ImportError("google.genai is required for Gemini API access") from exc

log = get("gemini")


class GeminiKeysExhaustedError(RuntimeError):
    """Raised when every configured key is still in its cooldown window."""

    def __init__(self) -> None:
        # Keep 429 in the message so existing graceful-fallback paths recognise
        # this as quota exhaustion rather than an unrelated backend failure.
        super().__init__("429: all Gemini API keys are cooling down")


def _is_rate_limit_error(exc: Exception) -> bool:
    message = (str(exc) or "").upper()
    status_code = getattr(exc, "status_code", None)
    code = getattr(exc, "code", None)
    return (
        status_code == 429
        or code == 429
        or "RESOURCE_EXHAUSTED" in message
        or "429" in message
    )


class GeminiKeyManager:
    def __init__(self, keys: list[str] | None = None, cooldown_s: float | None = None):
        configured = keys if keys is not None else config.GEMINI_API_KEYS
        entries = [(slot, key) for slot, key in enumerate(configured, start=1) if key]
        self.keys = [key for _, key in entries]
        self._key_numbers = {key: slot for slot, key in entries}
        if not self.keys and config.GOOGLE_API_KEY:
            self.keys = [config.GOOGLE_API_KEY]
            self._key_numbers = {config.GOOGLE_API_KEY: 1}
        self.cooldown_s = config.GEMINI_KEY_COOLDOWN_S if cooldown_s is None else cooldown_s
        self._lock = threading.Lock()
        self._position = 0
        self._unavailable_until: dict[str, float] = {}
        self._clients: dict[str, Any] = {}

    def _now(self) -> float:
        return time.monotonic()

    def _available(self, key: str) -> bool:
        return self._now() >= self._unavailable_until.get(key, 0.0)

    def _rotate_to_available(self) -> str | None:
        if not self.keys:
            return None
        for offset in range(len(self.keys)):
            index = (self._position + offset) % len(self.keys)
            if self._available(self.keys[index]):
                self._position = index
                return self.keys[index]
        return None

    def current_key(self) -> str | None:
        with self._lock:
            return self._rotate_to_available()

    def current_key_number(self) -> int | None:
        key = self.current_key()
        return self._key_numbers.get(key) if key else None

    def get_current_client(self) -> tuple[str, Any]:
        """Return a matching key/client pair, atomically selected."""
        with self._lock:
            key = self._rotate_to_available()
            if not key:
                raise GeminiKeysExhaustedError()
            client = self._clients.get(key)
            if client is None:
                genai = _import_genai()
                client = genai.Client(api_key=key)
                self._clients[key] = client
            return key, client

    def get_client(self) -> Any:
        """Compatibility accessor for consumers that only need the client."""
        return self.get_current_client()[1]

    def mark_rate_limited(self, key: str) -> None:
        with self._lock:
            if key not in self.keys:
                return
            if not self._available(key):
                return
            self._unavailable_until[key] = self._now() + self.cooldown_s
            next_key = self._rotate_to_available()

        if next_key is not None:
            log.info("[Gemini] Key %s rate limited.", self._key_numbers[key])
            log.info("[Gemini] Switched to Key %s.", self._key_numbers[next_key])
            log.info("[Gemini] Cooldown expires in %.0fs.", self.cooldown_s)
        else:
            log.info("[Gemini] Key %s rate limited.", self._key_numbers[key])
            log.info("[Gemini] No Gemini key available.")
            log.info("[Gemini] Cooldown expires in %.0fs.", self.cooldown_s)

    def has_available_key(self) -> bool:
        return self.current_key() is not None

    def get_key_count(self) -> int:
        return len(self.keys)


class GeminiModelsProxy:
    def __init__(self, manager: GeminiKeyManager) -> None:
        self._manager = manager

    def _call(self, method_name: str, *args: Any, **kwargs: Any) -> Any:
        last_err: Exception | None = None
        attempts = max(self._manager.get_key_count(), 1)
        for _ in range(attempts):
            try:
                key, client = self._manager.get_current_client()
            except GeminiKeysExhaustedError:
                break
            method = getattr(client.models, method_name)
            try:
                return method(*args, **kwargs)
            except Exception as exc:
                last_err = exc
                if _is_rate_limit_error(exc):
                    self._manager.mark_rate_limited(key)
                    continue
                raise
        if last_err is not None:
            raise last_err
        raise GeminiKeysExhaustedError()

    def generate_content(self, *args: Any, **kwargs: Any) -> Any:
        return self._call("generate_content", *args, **kwargs)

    def generate_content_stream(self, *args: Any, **kwargs: Any) -> Any:
        last_err: Exception | None = None
        attempts = max(self._manager.get_key_count(), 1)
        for _ in range(attempts):
            try:
                key, client = self._manager.get_current_client()
            except GeminiKeysExhaustedError:
                break
            yielded = False
            try:
                stream = getattr(client.models, "generate_content_stream")(*args, **kwargs)
                for chunk in stream:
                    yielded = True
                    yield chunk
                return
            except Exception as exc:
                last_err = exc
                if _is_rate_limit_error(exc) and not yielded:
                    self._manager.mark_rate_limited(key)
                    continue
                raise
        if last_err is not None:
            raise last_err
        raise GeminiKeysExhaustedError()


class GeminiApiClient:
    def __init__(self, manager: GeminiKeyManager) -> None:
        self.models = GeminiModelsProxy(manager)


GEMINI_KEY_MANAGER = GeminiKeyManager()
GEMINI_API_CLIENT = GeminiApiClient(GEMINI_KEY_MANAGER)
