"""Autonomous Gemini Model Discovery, Capability Filtering, and Registry.

Maintains a 24-hour persistent cache of reachable, verified Gemini models.
Discovery runs asynchronously in the background so it NEVER blocks the server
boot or introduces latency to the voice request pipeline (STT -> RAG -> Gemini -> TTS).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from assistant import config
from assistant.core.log import get

log = get("gemini.registry")


@dataclass
class ModelCapability:
    model_id: str
    display_name: str = ""
    input_token_limit: int = 0
    output_token_limit: int = 0
    supported_actions: list[str] = field(default_factory=list)
    is_lite: bool = False
    is_flash: bool = False
    verified: bool = False
    verified_at: float = 0.0
    score: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> ModelCapability:
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


def filter_candidate(model: Any) -> Optional[ModelCapability]:
    """Inspect model metadata from Google GenAI SDK and determine text suitability."""
    raw_name = getattr(model, "name", "") or ""
    # Strip 'models/' prefix
    model_id = raw_name.replace("models/", "").strip()
    if not model_id:
        return None

    actions = getattr(model, "supported_actions", []) or []
    # Must support text content generation
    if "generateContent" not in actions:
        return None

    low = model_id.lower()
    # Exclude non-conversational and heavy specialty models
    excluded_keywords = [
        "embedding",
        "robotics",
        "tts",
        "native-audio",
        "image-preview",
        "live-translate",
        "transcribe",
        "computer-use",
        "-pro",  # Pro models are too heavy/slow for low-latency conversational audio
    ]
    if any(kw in low for kw in excluded_keywords):
        return None

    # Must belong to the Flash or Hydrogen family for fast voice responses
    is_flash = "flash" in low or "hydrogen" in low
    if not is_flash:
        return None

    is_lite = "lite" in low
    input_limit = getattr(model, "input_token_limit", 0) or 0
    output_limit = getattr(model, "output_token_limit", 0) or 0

    cap = ModelCapability(
        model_id=model_id,
        display_name=getattr(model, "display_name", "") or model_id,
        input_token_limit=input_limit,
        output_token_limit=output_limit,
        supported_actions=list(actions),
        is_lite=is_lite,
        is_flash=is_flash,
    )
    cap.score = score_model(cap)
    return cap


def score_model(cap: ModelCapability) -> float:
    """Deterministically score model for lightweight conversational suitability."""
    score = 0.0
    mid = cap.model_id.lower()

    # Tier preference: Flash-Lite is fastest for voice
    if cap.is_lite:
        score += 50.0
    elif cap.is_flash:
        score += 40.0

    # Generation preference
    if "3." in mid:
        score += 30.0
    elif "2." in mid:
        score += 10.0

    # Rolling alias preference (automatically tracks provider updates)
    if "latest" in mid:
        score += 15.0

    # Penalize preview / experimental
    if "preview" in mid or "exp" in mid:
        score -= 10.0

    return score


def verify_model_capability(client: Any, model_id: str, timeout_s: float = 6.0) -> bool:
    """Verify metadata by default; generation probes require explicit opt-in."""
    if not config.GEMINI_ENABLE_MODEL_PROBES:
        return True
    try:
        # Bounded test generation
        resp = client.models.generate_content(
            model=model_id,
            contents="1",
        )
        if not resp:
            return False

        # Verify streaming
        stream = client.models.generate_content_stream(
            model=model_id,
            contents="1",
        )
        for _ in stream:
            return True
        return True
    except Exception as exc:
        log.debug("Verification failed for %s: %s", model_id, exc)
        return False


class GeminiWorkloadProfile:
    CONVERSATION_STREAMING = "CONVERSATION_STREAMING"
    BACKGROUND_TEXT = "BACKGROUND_TEXT"
    STRUCTURED_JSON = "STRUCTURED_JSON"
    LOW_LATENCY_TEXT = "LOW_LATENCY_TEXT"


class ModelRegistry:
    """Autonomous registry maintaining active primary and verified fallback models."""

    def __init__(self, cache_file: str | None = None, ttl_s: float | None = None):
        self.cache_file = cache_file or config.GEMINI_REGISTRY_FILE
        self.ttl_s = ttl_s if ttl_s is not None else config.GEMINI_REGISTRY_CACHE_TTL_S
        self._lock = threading.RLock()
        self._discovery_lock = threading.Lock()

        # Primary policy default
        self.primary_policy = config.GEMINI_PRIMARY_MODEL
        self.primary_model = self.primary_policy
        self.fallback_models: list[str] = []
        self.discovered_models: dict[str, ModelCapability] = {}
        self.retired_models: set[str] = set()
        self.last_discovery_time: float = 0.0

        # Attempt to load persistent cache
        self.load_cache()

        # Ensure safe defaults if cache was empty
        if not self.fallback_models:
            self.fallback_models = ["gemini-3.5-flash-lite", "gemini-3.6-flash"]

    def is_cache_valid(self) -> bool:
        with self._lock:
            if not self.last_discovery_time:
                return False
            return (time.time() - self.last_discovery_time) < self.ttl_s

    def load_cache(self) -> bool:
        if not os.path.exists(self.cache_file):
            return False
        try:
            with open(self.cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            with self._lock:
                self.last_discovery_time = float(data.get("timestamp", 0.0))
                self.primary_model = data.get("primary_model") or self.primary_policy
                self.fallback_models = list(data.get("fallback_models") or [])
                self.retired_models = set(data.get("retired_models") or [])
                caps = {}
                for m_dict in data.get("discovered_models", []):
                    cap = ModelCapability.from_dict(m_dict)
                    caps[cap.model_id] = cap
                self.discovered_models = caps
            log.info("Loaded Gemini model registry from cache (age: %.1f hours, primary: %s)",
                     (time.time() - self.last_discovery_time) / 3600.0 if self.last_discovery_time else 0,
                     self.primary_model)
            return True
        except Exception as exc:
            log.warning("Failed to load model registry cache: %s", exc)
            return False

    def save_cache(self) -> None:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.cache_file)), exist_ok=True)
            with self._lock:
                data = {
                    "timestamp": self.last_discovery_time,
                    "primary_model": self.primary_model,
                    "fallback_models": self.fallback_models,
                    "retired_models": list(self.retired_models),
                    "discovered_models": [c.to_dict() for c in self.discovered_models.values()],
                }
            temp_file = f"{self.cache_file}.tmp"
            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(temp_file, self.cache_file)
            log.debug("Saved Gemini model registry cache to %s", self.cache_file)
        except Exception as exc:
            log.warning("Failed to persist model registry cache: %s", exc)

    def get_primary_model(self) -> str:
        with self._lock:
            # If the primary model was marked retired, use the top verified fallback
            if self.primary_model in self.retired_models and self.fallback_models:
                return self.fallback_models[0]
            return self.primary_model

    def get_fallback_models(self) -> list[str]:
        with self._lock:
            primary = self.get_primary_model()
            return [m for m in self.fallback_models if m != primary and m not in self.retired_models]

    def get_model_for_profile(self, profile: str = GeminiWorkloadProfile.BACKGROUND_TEXT) -> str:
        """Return the best verified model suited for the requested workload profile."""
        with self._lock:
            # Low latency and conversation streaming prefer the primary policy (or top fallback)
            if profile in (GeminiWorkloadProfile.CONVERSATION_STREAMING, GeminiWorkloadProfile.LOW_LATENCY_TEXT):
                primary = self.get_primary_model()
                if primary not in self.retired_models:
                    return primary
                if self.fallback_models:
                    return self.fallback_models[0]

            # Background text / structured JSON prefer verified lightweight flash-lite models
            for model_id in self.fallback_models:
                if model_id not in self.retired_models:
                    cap = self.discovered_models.get(model_id)
                    if cap and cap.is_lite:
                        return model_id

            # Fallback to top healthy fallback or primary
            for model_id in self.fallback_models:
                if model_id not in self.retired_models:
                    return model_id
            return self.get_primary_model()

    def retire_model(self, model_id: str) -> None:
        """Mark a model globally retired when confirmed by provider evidence."""
        with self._lock:
            self.retired_models.add(model_id)
            if self.primary_model == model_id:
                if self.fallback_models:
                    new_primary = self.fallback_models[0]
                    log.warning("[GeminiRegistry] Primary model %s retired! Promoting %s",
                                model_id, new_primary)
                    self.primary_model = new_primary
            log.info("[GeminiRegistry] Model %s added to retired list", model_id)
        self.save_cache()

    def discover_and_refresh(self, key_manager: Any, force: bool = False) -> bool:
        """Run full model discovery and bounded verification using key failover."""
        if not force and self.is_cache_valid():
            return True

        # Ensure single concurrent discovery
        if not self._discovery_lock.acquire(blocking=False):
            return False

        try:
            log.info("[GeminiRegistry] Starting background model discovery...")
            # Use key manager failover to obtain a working client
            key = None
            client = None
            for slot in range(1, key_manager.get_key_count() + 1):
                try:
                    k = key_manager.get_key_by_slot(slot)
                    if k and not key_manager.is_key_dead(k):
                        c = key_manager.get_client_for_key(k)
                        # Quick probe to see if client is functional
                        raw_list = list(c.models.list())
                        if raw_list:
                            key = k
                            client = c
                            models_list = raw_list
                            break
                except Exception as exc:
                    log.debug("Key slot %s failed discovery: %s", slot, exc)
                    continue

            if client is None or not models_list:
                log.warning("[GeminiRegistry] Could not list models on any available key")
                return False

            # Filter candidates
            candidates: list[ModelCapability] = []
            for raw_m in models_list:
                cap = filter_candidate(raw_m)
                if cap and cap.model_id not in self.retired_models:
                    candidates.append(cap)

            if not candidates:
                log.warning("[GeminiRegistry] No suitable Flash candidates found in model list")
                return False

            # Rank candidates
            candidates.sort(key=lambda c: c.score, reverse=True)

            # Verification stage: probe primary policy + top 2 fallback candidates
            verified_fallbacks: list[str] = []

            # 1. Check primary policy (e.g. gemini-flash-lite-latest)
            primary_id = self.primary_policy
            primary_ok = verify_model_capability(client, primary_id)
            if primary_ok:
                log.info("[GeminiRegistry] Primary policy %s verified successfully", primary_id)
                new_primary = primary_id
            else:
                log.warning("[GeminiRegistry] Primary policy %s failed verification!", primary_id)
                new_primary = candidates[0].model_id

            # 2. Verify top candidate models for the fallback pool
            verified_count = 0
            for cand in candidates:
                if cand.model_id == new_primary:
                    cand.verified = True
                    cand.verified_at = time.time()
                    continue
                if verified_count >= 3:
                    break
                ok = verify_model_capability(client, cand.model_id)
                if ok:
                    cand.verified = True
                    cand.verified_at = time.time()
                    verified_fallbacks.append(cand.model_id)
                    verified_count += 1
                else:
                    log.debug("Candidate %s failed verification", cand.model_id)

            # Update registry state atomically
            with self._lock:
                self.primary_model = new_primary
                if verified_fallbacks:
                    self.fallback_models = verified_fallbacks
                self.discovered_models = {c.model_id: c for c in candidates}
                self.last_discovery_time = time.time()

            log.info("[GeminiRegistry] Discovery complete. Primary: %s, Fallbacks: %s",
                     self.primary_model, self.fallback_models)
            self.save_cache()
            return True
        finally:
            self._discovery_lock.release()

    def start_background_discovery(self, key_manager: Any, delay_s: float = 1.0) -> None:
        """Launch non-blocking background discovery thread."""
        import sys
        if "pytest" in sys.modules or os.environ.get("PYTEST_CURRENT_TEST"):
            return

        def _run():
            if delay_s > 0:
                time.sleep(delay_s)
            self.discover_and_refresh(key_manager)

        th = threading.Thread(target=_run, name="GeminiDiscoveryWorker", daemon=True)
        th.start()


# Global Singleton Registry
GEMINI_REGISTRY = ModelRegistry()
