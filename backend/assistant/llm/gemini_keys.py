from __future__ import annotations

import threading
import time
import json
import re
import random
from typing import Any

from assistant import config
from assistant.core.log import get

log = get("gemini")


def _import_genai():
    try:
        from google import genai
        return genai
    except Exception as exc:
        raise ImportError("google.genai is required for Gemini API access") from exc


class GeminiKeysExhaustedError(RuntimeError):
    """Raised when every configured key is unavailable or in cooldown."""

    def __init__(self, message: str = "429: all Gemini API keys are cooling down") -> None:
        super().__init__(message)


# ---- Error Classification --------------------------------------------------

class GeminiErrorType:
    RATE_LIMIT = "RATE_LIMIT"                  # 429 / RESOURCE_EXHAUSTED
    MODEL_UNSUPPORTED = "MODEL_UNSUPPORTED"    # 404 / NOT_FOUND / not available to new users
    INVALID_KEY = "INVALID_KEY"                # 400 API_KEY_INVALID / 403 PERMISSION_DENIED
    SERVER_TRANSIENT = "SERVER_TRANSIENT"      # 500 / 502 / 503 / 504 / UNAVAILABLE
    NETWORK_ERROR = "NETWORK_ERROR"            # Timeout / Connection reset
    UNKNOWN = "UNKNOWN"


class GeminiQuotaScope:
    MODEL = "MODEL"
    PROJECT = "PROJECT"
    RPM = "RPM"
    TPM = "TPM"
    RPD = "RPD"
    UNKNOWN = "UNKNOWN"


class GeminiQuotaDimension:
    RPM = "RPM"
    TPM = "TPM"
    RPD = "RPD"
    UNKNOWN = "UNKNOWN"


def error_details(exc: Exception) -> dict[str, Any]:
    """Extract independent quota dimensions from Google's structured error."""
    raw = str(exc) or ""
    data = getattr(exc, "response_json", None)
    if not isinstance(data, dict):
        try:
            data = json.loads(raw)
        except Exception:
            data = {}
    text = json.dumps(data, ensure_ascii=False).upper() + " " + raw.upper()
    violations = []
    for detail in (data.get("error", {}).get("details", []) if isinstance(data, dict) else []):
        if isinstance(detail, dict) and "quotaMetric" in detail:
            violations.append(detail)
        violations.extend(v for v in detail.get("violations", []) if isinstance(v, dict)) if isinstance(detail, dict) else None
    joined = " ".join(json.dumps(v, ensure_ascii=False) for v in violations).upper() or text
    dimension = GeminiQuotaDimension.UNKNOWN
    if "PERDAY" in joined or "PER_DAY" in joined or "REQUESTS_PER_DAY" in joined:
        dimension = GeminiQuotaDimension.RPD
    elif "TOKEN" in joined and ("MINUTE" in joined or "PERMINUTE" in joined):
        dimension = GeminiQuotaDimension.TPM
    elif "PERMINUTE" in joined or "PER_MINUTE" in joined or "REQUESTS_PER_MINUTE" in joined:
        dimension = GeminiQuotaDimension.RPM
    dims = {}
    for violation in violations:
        dims.update(violation.get("quotaDimensions") or {})
    model_dimension = dims.get("model")
    project_dimension = dims.get("project")
    if "PERPROJECT" in joined or "PROJECT" in joined or project_dimension:
        scope = GeminiQuotaScope.PROJECT
    elif model_dimension:
        scope = GeminiQuotaScope.MODEL
    else:
        scope = GeminiQuotaScope.UNKNOWN
    metric = None
    m = re.search(r"quotaMetric[\"']?\s*[:=]\s*[\"']([^\"']+)", raw, re.I)
    if m:
        metric = m.group(1)
    if metric is None and violations:
        metric = next((v.get("quotaMetric") for v in violations if v.get("quotaMetric")), None)
    retry_after = None
    m = re.search(r"retryDelay[\"']?\s*[:=]\s*[\"']?([0-9]+(?:\.[0-9]+)?)", raw, re.I)
    if m:
        retry_after = float(m.group(1))
    if retry_after is None and isinstance(data, dict):
        for detail in data.get("error", {}).get("details", []):
            if isinstance(detail, dict) and detail.get("retryDelay"):
                value = str(detail["retryDelay"]).rstrip("s")
                try:
                    retry_after = float(value)
                except ValueError:
                    pass
                break
    limit = None
    m = re.search(r"\blimit\s*[:=]\s*([0-9]+)", raw, re.I)
    if m:
        limit = int(m.group(1))
    result = {
        "quota_scope": scope,
        "quota_dimension": dimension,
        "quota_metric": metric,
        "model_dimension": model_dimension,
        "project_dimension": project_dimension,
        "quota_limit": limit,
        "retry_delay": retry_after,
        "retry_after_s": retry_after,
        "project_id": getattr(exc, "project_id", None),
        "raw": raw[:1200],
    }
    # Backward-compatible alias for existing callers/tests.
    result["scope"] = scope
    return result


class GeminiDispatchLimiter:
    """Process-local admission control for all outbound generation attempts.

    Spacing applies only while another call is still in flight (a burst). A
    sequential chain such as STT -> classifier -> reply dispatches immediately.
    """

    def __init__(self):
        self._condition = threading.Condition()
        self._last_dispatch = 0.0
        self._in_flight = 0

    def acquire(self) -> None:
        interval = max(0.0, float(config.GEMINI_MIN_DISPATCH_INTERVAL))
        with self._condition:
            while self._in_flight and interval > 0:
                wait = interval - (time.monotonic() - self._last_dispatch)
                if wait <= 0:
                    break
                self._condition.wait(timeout=wait)
            self._last_dispatch = time.monotonic()
            self._in_flight += 1

    def release(self) -> None:
        with self._condition:
            self._in_flight = max(0, self._in_flight - 1)
            self._condition.notify_all()


_DISPATCH_LIMITER = GeminiDispatchLimiter()


# Architectural alias
ErrorCategory = GeminiErrorType


def classify_error(exc: Exception) -> str:
    """Classify Google Gemini API exceptions into clean architectural categories."""
    message = (str(exc) or "").upper()
    status_code = getattr(exc, "status_code", getattr(exc, "code", None))

    # 400 / 403: Invalid credential or permission issue on the key itself
    if (status_code in (400, 403) or "API_KEY_INVALID" in message
            or "API KEY NOT VALID" in message or "PERMISSION_DENIED" in message
            or "API KEY EXPIRED" in message or "403" in message
            or ("400" in message and ("API" in message or "KEY" in message))):
        if "INVALID_ARGUMENT" in message and "API" not in message and "KEY" not in message:
            return GeminiErrorType.UNKNOWN
        return GeminiErrorType.INVALID_KEY

    # 429: Rate Limit / Quota Exhaustion
    if (status_code == 429 or "RESOURCE_EXHAUSTED" in message or "429" in message
            or "QUOTA EXCEEDED" in message or "RATE LIMIT" in message):
        return GeminiErrorType.RATE_LIMIT

    # 404: Model deprecation, retirement, or account-tier exclusion
    if (status_code == 404 or "NOT_FOUND" in message
            or "NO LONGER AVAILABLE" in message or "NOT SUPPORTED FOR GENERATECONTENT" in message
            or "MODEL NOT FOUND" in message or "DOES NOT EXIST" in message
            or ("NOT FOUND" in message and "MODEL" in message)):
        return GeminiErrorType.MODEL_UNSUPPORTED

    # 5xx: Server transient errors
    if (status_code in (500, 502, 503, 504) or "UNAVAILABLE" in message
            or "500" in message or "502" in message or "503" in message or "504" in message
            or "INTERNAL SERVER ERROR" in message or "SERVICE UNAVAILABLE" in message):
        return GeminiErrorType.SERVER_TRANSIENT

    # Timeouts and network connection failures
    if (isinstance(exc, (TimeoutError, ConnectionError))
            or "CONNECTION RESET" in message or "TIMED OUT" in message
            or "TIMEOUT" in message or "NETWORK" in message or "CONNECTION REFUSED" in message):
        return GeminiErrorType.NETWORK_ERROR

    return GeminiErrorType.UNKNOWN


def _should_rotate_key(exc: Exception) -> bool:
    """Legacy compatibility helper."""
    category = classify_error(exc)
    return category in (GeminiErrorType.RATE_LIMIT, GeminiErrorType.INVALID_KEY,
                        GeminiErrorType.MODEL_UNSUPPORTED)


# ---- Autonomous Key Manager with Two-Level Health --------------------------

class GeminiKeyManager:
    """Sequential sticky key manager with independent (model, key) health tracking."""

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

        # Level 1: Global Key Health (keys marked permanently bad for this session)
        self._dead_keys: set[str] = set()

        # Level 2: Model-Key Health
        # (model, key) -> timestamp when cooldown expires
        self._model_cooldowns: dict[tuple[str, str], float] = {}
        # (model, key) pairs confirmed 404 (does NOT poison other models on this key)
        self._model_unsupported: set[tuple[str, str]] = set()
        self._project_ids = {
            key: (config.GEMINI_KEY_PROJECT_IDS[slot - 1]
                  if slot - 1 < len(config.GEMINI_KEY_PROJECT_IDS)
                  and config.GEMINI_KEY_PROJECT_IDS[slot - 1] else None)
            for slot, key in entries
        }
        self._project_cooldowns: dict[tuple[str, str], float] = {}
        self._last_quota_failure: dict[tuple[str, str], dict[str, Any]] = {}

        # Legacy global compatibility map
        self._unavailable_until: dict[str, float] = {}
        self._clients: dict[str, Any] = {}

    def _now(self) -> float:
        return time.monotonic()

    def _is_available(self, key: str, model: str | None = None) -> bool:
        if key in self._dead_keys:
            return False

        # Global legacy cooldown
        if self._now() < self._unavailable_until.get(key, 0.0):
            return False

        # Model-specific checks if a model is specified
        if model:
            project = self.project_id(key)
            if self._now() < max(self._project_cooldowns.get((project, model), 0.0),
                                 self._project_cooldowns.get((project, "*"), 0.0)):
                return False
            if (model, key) in self._model_unsupported:
                return False
            if self._now() < self._model_cooldowns.get((model, key), 0.0):
                return False

        return True

    def _available(self, key: str) -> bool:
        """Legacy compatibility accessor."""
        return self._is_available(key, None)

    def _rotate_to_available(self, model: str | None = None) -> str | None:
        """Select current sticky key; advance sequentially if current key is unavailable."""
        if not self.keys:
            return None
        for offset in range(len(self.keys)):
            index = (self._position + offset) % len(self.keys)
            key = self.keys[index]
            if self._is_available(key, model):
                self._position = index
                return key
        return None

    def current_key(self, model: str | None = None) -> str | None:
        with self._lock:
            return self._rotate_to_available(model)

    def current_key_number(self, model: str | None = None) -> int | None:
        key = self.current_key(model)
        return self._key_numbers.get(key) if key else None

    def get_key_for_model(self, model: str | None = None) -> tuple[str | None, int | None]:
        """Atomically return the current sticky key and slot number for a model."""
        with self._lock:
            key = self._rotate_to_available(model)
            num = self._key_numbers.get(key) if key else None
            return key, num

    def get_client_for_key(self, key: str) -> Any:
        """Return a cached or newly initialized google.genai.Client for a key."""
        client = self._clients.get(key)
        if client is None:
            genai = _import_genai()
            client = genai.Client(api_key=key)
            self._clients[key] = client
        return client

    def get_client_for_model(self, model: str | None = None) -> tuple[str, Any]:
        """Atomically obtain the sticky healthy key and client for a specific model."""
        with self._lock:
            key = self._rotate_to_available(model)
            if not key:
                raise GeminiKeysExhaustedError()
            client = self.get_client_for_key(key)
            return key, client

    def get_current_client(self) -> tuple[str, Any]:
        """Backward-compatible client accessor."""
        return self.get_client_for_model(None)

    def get_client(self) -> Any:
        return self.get_current_client()[1]

    def mark_rate_limited(self, key: str, model: str | None = None) -> None:
        """Mark a rate-limit condition with scoped cooldown."""
        with self._lock:
            if key not in self.keys:
                return

            expire_time = self._now() + self.cooldown_s
            if model:
                self._model_cooldowns[(model, key)] = expire_time
            else:
                # Legacy callers without a model still receive global cooldown.
                self._unavailable_until[key] = expire_time

            prev_slot = self._key_numbers.get(key, "?")
            # Advance sticky pointer sequentially
            self._position = (self._position + 1) % len(self.keys)
            next_key = self._rotate_to_available(model)

        if next_key is not None:
            next_slot = self._key_numbers.get(next_key, "?")
            log.info("[Gemini] Key slot_%s rate limited%s. Switched to slot_%s (cooldown: %.0fs)",
                     prev_slot, f" on {model}" if model else "", next_slot, self.cooldown_s)
        else:
            log.info("[Gemini] Key slot_%s rate limited%s. All Gemini keys cooling down.",
                     prev_slot, f" on {model}" if model else "")

    def mark_model_unsupported(self, model: str, key: str) -> None:
        """Record model-specific 404 without poisoning the key for other models."""
        with self._lock:
            self._model_unsupported.add((model, key))
            slot = self._key_numbers.get(key, "?")
            log.info("[Gemini] Model %s unsupported for key slot_%s (key remains active for other models)",
                     model, slot)

    def project_id(self, key: str) -> str:
        return self._project_ids.get(key) or f"UNKNOWN:{self._key_numbers.get(key, '?')}"

    def mark_quota_failure(self, key: str, model: str | None, exc: Exception) -> dict[str, Any]:
        details = error_details(exc)
        project = details.get("project_id") or self.project_id(key)
        cooldown = details.get("retry_after_s") or self.cooldown_s
        with self._lock:
            if model:
                self._model_cooldowns[(model, key)] = self._now() + cooldown
            if config.GEMINI_ENABLE_QUOTA_TRACKING:
                self._last_quota_failure[(project, model or "")] = details
            # Sibling-key suppression is safe only when a real project ID is known.
            if (config.GEMINI_ENABLE_PROJECT_AWARE_ROUTING
                    and details.get("quota_scope") == GeminiQuotaScope.PROJECT
                    and not project.startswith("UNKNOWN:")):
                project_key = model if details.get("model_dimension") else "*"
                self._project_cooldowns[(project, project_key)] = self._now() + cooldown
        return details

    def last_quota_failure(self, key: str, model: str | None = None) -> dict[str, Any] | None:
        return self._last_quota_failure.get((self.project_id(key), model or ""))

    def mark_key_dead(self, key: str) -> None:
        """Record permanent authentication/credential revocation on a key."""
        with self._lock:
            self._dead_keys.add(key)
            slot = self._key_numbers.get(key, "?")
            log.warning("[Gemini] Key slot_%s permanently invalid/revoked", slot)
            self._position = (self._position + 1) % len(self.keys)

    def mark_error(self, key: str, model: str | None = None, error: Exception | None = None) -> str:
        """Classify an error and record health tracking appropriately."""
        category = classify_error(error) if error else GeminiErrorType.UNKNOWN
        if category == GeminiErrorType.INVALID_KEY:
            self.mark_key_dead(key)
        elif category == GeminiErrorType.MODEL_UNSUPPORTED:
            if model:
                self.mark_model_unsupported(model, key)
        elif category == GeminiErrorType.RATE_LIMIT or (error and _should_rotate_key(error)):
            self.mark_rate_limited(key, model)
        return category

    def is_key_dead(self, key: str) -> bool:
        with self._lock:
            return key in self._dead_keys

    def is_key_healthy_for_model(self, key: str, model: str | None = None) -> bool:
        """Check if a specific key is currently healthy for a model."""
        with self._lock:
            return self._is_available(key, model)

    def is_model_unsupported_on_all_keys(self, model: str) -> bool:
        """Return True only if every configured key has confirmed this model is unsupported (404)."""
        with self._lock:
            if not self.keys:
                return False
            return all((model, k) in self._model_unsupported for k in self.keys)

    def get_key_by_slot(self, slot: int) -> str | None:
        for k, s in self._key_numbers.items():
            if s == slot:
                return k
        return None

    def has_available_key(self, model: str | None = None) -> bool:
        return self.current_key(model) is not None

    def get_key_count(self) -> int:
        return len(self.keys)


# ---- Models Proxy with Error Routing & Mid-Stream Invariant ----------------

class GeminiModelsProxy:
    def __init__(self, manager: GeminiKeyManager) -> None:
        self._manager = manager

    @staticmethod
    def _extract_model(args: tuple, kwargs: dict) -> str | None:
        if "model" in kwargs and isinstance(kwargs["model"], str):
            return kwargs["model"]
        if args and isinstance(args[0], str):
            return args[0]
        return None

    def _call(self, method_name: str, *args: Any, **kwargs: Any) -> Any:
        model = self._extract_model(args, kwargs)
        last_err: Exception | None = None
        attempts = min(max(self._manager.get_key_count(), 1), config.GEMINI_MAX_KEY_ATTEMPTS)

        transient_retries = 0
        for attempt in range(1, attempts + 1):
            try:
                key, client = self._manager.get_client_for_model(model)
            except GeminiKeysExhaustedError:
                break

            method = getattr(client.models, method_name)
            started = time.perf_counter()
            slot = self._manager._key_numbers.get(key, "?")
            log.info("[GeminiAttempt] model=%s key_slot=%s key_suffix=...%s project=%s attempt=%s method=%s",
                     model, slot, key[-4:], self._manager.project_id(key), attempt, method_name)
            try:
                _DISPATCH_LIMITER.acquire()
                try:
                    result = method(*args, **kwargs)
                finally:
                    _DISPATCH_LIMITER.release()
                log.info("[GeminiAttempt] model=%s key_slot=%s status=success latency_ms=%.1f method=%s",
                         model, slot, (time.perf_counter() - started) * 1000, method_name)
                return result
            except Exception as exc:
                last_err = exc
                err_category = classify_error(exc)
                details = error_details(exc)
                log.warning("[GeminiAttempt] model=%s key_slot=%s status=error category=%s quota_scope=%s quota_metric=%s retry_after=%s latency_ms=%.1f method=%s",
                            model, slot, err_category, details.get("scope"), details.get("quota_metric"),
                            details.get("retry_after_s"), (time.perf_counter() - started) * 1000, method_name)

                if err_category == GeminiErrorType.RATE_LIMIT:
                    self._manager.mark_quota_failure(key, model, exc)
                    self._manager.mark_rate_limited(key, model)
                    continue

                if err_category == GeminiErrorType.INVALID_KEY:
                    self._manager.mark_key_dead(key)
                    continue

                if err_category == GeminiErrorType.MODEL_UNSUPPORTED:
                    if model:
                        self._manager.mark_model_unsupported(model, key)
                    # For a model 404, re-raise so caller can switch models on the same key
                    raise

                if err_category in (GeminiErrorType.SERVER_TRANSIENT, GeminiErrorType.NETWORK_ERROR):
                    if transient_retries < config.GEMINI_TRANSIENT_MAX_RETRIES:
                        delay = min(config.GEMINI_TRANSIENT_BACKOFF_MAX_S,
                                    config.GEMINI_TRANSIENT_BACKOFF_BASE_S * (2 ** transient_retries))
                        transient_retries += 1
                        time.sleep(delay + random.uniform(0.0, delay * 0.25))
                        continue

                if _should_rotate_key(exc):
                    self._manager.mark_rate_limited(key, model)
                    continue

                raise

        if last_err is not None:
            raise last_err
        raise GeminiKeysExhaustedError()

    def generate_content(self, *args: Any, **kwargs: Any) -> Any:
        return self._call("generate_content", *args, **kwargs)

    def generate_content_stream(self, *args: Any, **kwargs: Any) -> Any:
        model = self._extract_model(args, kwargs)
        last_err: Exception | None = None
        attempts = min(max(self._manager.get_key_count(), 1), config.GEMINI_MAX_KEY_ATTEMPTS)

        transient_retries = 0
        for attempt in range(1, attempts + 1):
            try:
                key, client = self._manager.get_client_for_model(model)
            except GeminiKeysExhaustedError:
                break

            yielded = False
            started = time.perf_counter()
            slot = self._manager._key_numbers.get(key, "?")
            log.info("[GeminiAttempt] model=%s key_slot=%s key_suffix=...%s project=%s attempt=%s method=generate_content_stream",
                     model, slot, key[-4:], self._manager.project_id(key), attempt)
            try:
                _DISPATCH_LIMITER.acquire()
                try:
                    stream = getattr(client.models, "generate_content_stream")(*args, **kwargs)
                    for chunk in stream:
                        yielded = True
                        yield chunk
                finally:
                    _DISPATCH_LIMITER.release()
                return
            except Exception as exc:
                last_err = exc
                details = error_details(exc)
                log.warning("[GeminiAttempt] model=%s key_slot=%s status=error category=%s quota_scope=%s quota_metric=%s retry_after=%s stream_started=%s latency_ms=%.1f method=generate_content_stream",
                            model, slot, classify_error(exc), details.get("scope"), details.get("quota_metric"),
                            details.get("retry_after_s"), yielded, (time.perf_counter() - started) * 1000)
                # MID-STREAM INVARIANT: If tokens already yielded to TTS, NEVER retry/rotate!
                if yielded:
                    log.warning("[Gemini] Error mid-stream after content yielded — aborting stream without retry")
                    raise

                err_category = classify_error(exc)

                if err_category == GeminiErrorType.RATE_LIMIT:
                    self._manager.mark_quota_failure(key, model, exc)
                    self._manager.mark_rate_limited(key, model)
                    continue

                if err_category == GeminiErrorType.INVALID_KEY:
                    self._manager.mark_key_dead(key)
                    continue

                if err_category == GeminiErrorType.MODEL_UNSUPPORTED:
                    if model:
                        self._manager.mark_model_unsupported(model, key)
                    raise

                if err_category in (GeminiErrorType.SERVER_TRANSIENT, GeminiErrorType.NETWORK_ERROR):
                    if transient_retries < config.GEMINI_TRANSIENT_MAX_RETRIES:
                        delay = min(config.GEMINI_TRANSIENT_BACKOFF_MAX_S,
                                    config.GEMINI_TRANSIENT_BACKOFF_BASE_S * (2 ** transient_retries))
                        transient_retries += 1
                        time.sleep(delay + random.uniform(0.0, delay * 0.25))
                        continue

                if _should_rotate_key(exc):
                    self._manager.mark_rate_limited(key, model)
                    continue

                raise

        if last_err is not None:
            raise last_err
        raise GeminiKeysExhaustedError()


class GeminiApiClient:
    def __init__(self, manager: GeminiKeyManager) -> None:
        self.models = GeminiModelsProxy(manager)


# Global Singleton Instances
GEMINI_KEY_MANAGER = GeminiKeyManager()
GEMINI_API_CLIENT = GeminiApiClient(GEMINI_KEY_MANAGER)

# Asynchronously initiate background model discovery using the healthy key pool
try:
    from assistant.llm.gemini_registry import GEMINI_REGISTRY
    GEMINI_REGISTRY.start_background_discovery(GEMINI_KEY_MANAGER, delay_s=2.0)
except Exception as _reg_exc:
    log.debug("Deferred registry discovery initialization: %s", _reg_exc)
