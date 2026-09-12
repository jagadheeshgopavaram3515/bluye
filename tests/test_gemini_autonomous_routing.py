"""Comprehensive test suite for Autonomous Gemini Model Discovery & Key Routing."""

import json
import os
import sys
import tempfile
import time
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))

from assistant.llm import gemini_keys
from assistant.llm.gemini_keys import ErrorCategory, classify_error
from assistant.llm.gemini_registry import ModelCapability, ModelRegistry, filter_candidate, score_model


# =====================================================================
# 1. Error Classification Tests
# =====================================================================

def test_classify_error_rate_limit():
    assert classify_error(RuntimeError("429 Resource has been exhausted")) == ErrorCategory.RATE_LIMIT
    assert classify_error(RuntimeError("RESOURCE_EXHAUSTED: Quota exceeded for quota metric")) == ErrorCategory.RATE_LIMIT
    assert classify_error(RuntimeError("Rate limit exceeded")) == ErrorCategory.RATE_LIMIT


def test_classify_error_model_unsupported():
    err_msg = "404 NOT_FOUND: 'This model models/gemini-2.5-flash-lite is no longer available to new users.'"
    assert classify_error(RuntimeError(err_msg)) == ErrorCategory.MODEL_UNSUPPORTED
    assert classify_error(RuntimeError("models/gemini-1.0-pro is not found")) == ErrorCategory.MODEL_UNSUPPORTED


def test_classify_error_invalid_key():
    assert classify_error(RuntimeError("API_KEY_INVALID: Key not found")) == ErrorCategory.INVALID_KEY
    assert classify_error(RuntimeError("403 PERMISSION_DENIED: The caller does not have permission")) == ErrorCategory.INVALID_KEY
    assert classify_error(RuntimeError("400 Bad Request: API key expired")) == ErrorCategory.INVALID_KEY


def test_classify_error_server_transient():
    assert classify_error(RuntimeError("500 Internal Server Error")) == ErrorCategory.SERVER_TRANSIENT
    assert classify_error(RuntimeError("503 Service Unavailable: High load")) == ErrorCategory.SERVER_TRANSIENT
    assert classify_error(RuntimeError("UNAVAILABLE: The service is currently unable to handle the request")) == ErrorCategory.SERVER_TRANSIENT


def test_classify_error_network_error():
    assert classify_error(RuntimeError("Connection reset by peer")) == ErrorCategory.NETWORK_ERROR
    assert classify_error(TimeoutError("Request timed out after 10 seconds")) == ErrorCategory.NETWORK_ERROR


# =====================================================================
# 2. Two-Level Health Tracking & Isolation Tests
# =====================================================================

def test_level1_invalid_key_globally_disables_key():
    manager = gemini_keys.GeminiKeyManager(keys=["key1", "key2"], cooldown_s=60)
    assert manager.current_key_number() == 1

    # Key 1 gets invalid key error (403/API_KEY_INVALID)
    manager.mark_error("key1", model="gemini-flash-lite-latest", error=RuntimeError("API_KEY_INVALID"))

    # Key 1 is now globally dead
    assert manager.is_key_healthy_for_model("key1", "gemini-flash-lite-latest") is False
    assert manager.is_key_healthy_for_model("key1", "gemini-3.5-flash-lite") is False
    assert manager.current_key_number() == 2


def test_level2_model_404_preserves_key_for_other_models():
    manager = gemini_keys.GeminiKeyManager(keys=["key1", "key2"], cooldown_s=60)

    # Model A returns 404 NOT_FOUND on Key 1
    err_404 = RuntimeError("404 NOT_FOUND: models/gemini-2.5-flash-lite is no longer available to new users")
    manager.mark_error("key1", model="gemini-2.5-flash-lite", error=err_404)

    # Key 1 is NOT healthy for Model A
    assert manager.is_key_healthy_for_model("key1", "gemini-2.5-flash-lite") is False

    # But Key 1 IS STILL HEALTHY for Model B!
    assert manager.is_key_healthy_for_model("key1", "gemini-3.5-flash-lite") is True
    assert manager.is_key_healthy_for_model("key1", "gemini-flash-lite-latest") is True

    # Current key for Model B is still Key 1
    key_for_b, num_for_b = manager.get_key_for_model("gemini-3.5-flash-lite")
    assert key_for_b == "key1"
    assert num_for_b == 1

    # But for Model A, Key 1 is bypassed and Key 2 is selected
    key_for_a, num_for_a = manager.get_key_for_model("gemini-2.5-flash-lite")
    assert key_for_a == "key2"
    assert num_for_a == 2


def test_level2_rate_limit_cooldown_isolation():
    manager = gemini_keys.GeminiKeyManager(keys=["key1", "key2"], cooldown_s=60)

    # Rate limit Key 1 on Model A
    manager.mark_error("key1", model="gemini-flash-lite-latest", error=RuntimeError("429 RESOURCE_EXHAUSTED"))

    # Under current implementation, rate limit cools down (model, key)
    assert manager.is_key_healthy_for_model("key1", "gemini-flash-lite-latest") is False

    # Key 2 should be active now
    key, num = manager.get_key_for_model("gemini-flash-lite-latest")
    assert key == "key2"
    assert num == 2


# =====================================================================
# 3. Sticky Sequential Failover Tests
# =====================================================================

def test_sticky_sequential_failover():
    manager = gemini_keys.GeminiKeyManager(keys=["key1", "key2", "key3"], cooldown_s=60)

    # Key 1 is sticky across multiple healthy calls
    for _ in range(5):
        key, num = manager.get_key_for_model("gemini-flash-lite-latest")
        assert key == "key1"
        assert num == 1

    # Key 1 rate limited -> transitions to Key 2
    manager.mark_rate_limited("key1", model="gemini-flash-lite-latest")
    key, num = manager.get_key_for_model("gemini-flash-lite-latest")
    assert key == "key2"
    assert num == 2

    # Key 2 remains sticky
    for _ in range(5):
        key, num = manager.get_key_for_model("gemini-flash-lite-latest")
        assert key == "key2"
        assert num == 2

    # Key 2 rate limited -> transitions to Key 3
    manager.mark_rate_limited("key2", model="gemini-flash-lite-latest")
    key, num = manager.get_key_for_model("gemini-flash-lite-latest")
    assert key == "key3"
    assert num == 3


# =====================================================================
# 4. Mid-Stream Invariant Tests
# =====================================================================

def test_stream_failover_before_first_chunk():
    """If an error occurs before any token yields, failover to next key must occur."""
    manager = gemini_keys.GeminiKeyManager(keys=["key1", "key2"], cooldown_s=60)
    proxy = gemini_keys.GeminiModelsProxy(manager)

    client1 = MagicMock()
    client2 = MagicMock()
    manager._clients = {"key1": client1, "key2": client2}

    def fail_immediately(*args, **kwargs):
        raise RuntimeError("429 Quota Exceeded")

    def succeed_chunks(*args, **kwargs):
        chunk1 = MagicMock()
        chunk1.text = "Hello"
        chunk2 = MagicMock()
        chunk2.text = " world"
        return iter([chunk1, chunk2])

    client1.models.generate_content_stream.side_effect = fail_immediately
    client2.models.generate_content_stream.side_effect = succeed_chunks

    chunks = list(proxy.generate_content_stream("gemini-flash-lite-latest", contents="hi"))
    assert len(chunks) == 2
    assert chunks[0].text == "Hello"
    assert chunks[1].text == " world"
    # Verify it rotated to key 2
    assert manager.current_key_number() == 2


def test_mid_stream_error_never_retries():
    """CRITICAL INVARIANT: Once a chunk has yielded, never retry mid-stream."""
    manager = gemini_keys.GeminiKeyManager(keys=["key1", "key2"], cooldown_s=60)
    proxy = gemini_keys.GeminiModelsProxy(manager)

    client1 = MagicMock()
    client2 = MagicMock()
    manager._clients = {"key1": client1, "key2": client2}

    def fail_mid_stream():
        chunk = MagicMock()
        chunk.text = "First chunk"
        yield chunk
        raise RuntimeError("Network disconnected mid-stream")

    client1.models.generate_content_stream.return_value = fail_mid_stream()

    stream_iter = proxy.generate_content_stream("gemini-flash-lite-latest", contents="hi")
    first_chunk = next(stream_iter)
    assert first_chunk.text == "First chunk"

    # The next chunk should raise directly and NOT switch to client2
    import pytest
    with pytest.raises(RuntimeError, match="Network disconnected mid-stream"):
        next(stream_iter)

    # Client2 should NEVER have been called!
    assert client2.models.generate_content_stream.call_count == 0


# =====================================================================
# 5. Model Capability Filtering & Ranking Tests
# =====================================================================

def test_model_capability_scoring():
    # flash-lite vs flash vs pro
    cap_flash_lite = ModelCapability(
        model_id="gemini-3.5-flash-lite",
        display_name="Gemini 3.5 Flash Lite",
        supported_actions=["generateContent"],
        is_lite=True,
        is_flash=True,
    )
    cap_flash = ModelCapability(
        model_id="gemini-2.5-flash",
        display_name="Gemini 2.5 Flash",
        supported_actions=["generateContent"],
        is_lite=False,
        is_flash=True,
    )
    cap_pro = ModelCapability(
        model_id="gemini-2.5-pro",
        display_name="Gemini 2.5 Pro",
        supported_actions=["generateContent"],
        is_lite=False,
        is_flash=False,
    )

    score_lite = score_model(cap_flash_lite)
    score_fl = score_model(cap_flash)
    score_pr = score_model(cap_pro)

    assert score_lite > score_fl > score_pr


def test_filter_candidate_rejects_unsuitable_models():
    # Embedding model
    mock_embed = MagicMock()
    mock_embed.name = "models/text-embedding-004"
    mock_embed.supported_actions = ["embedContent"]
    assert filter_candidate(mock_embed) is None

    # Imagen
    mock_imagen = MagicMock()
    mock_imagen.name = "models/imagen-3.0-generate-002"
    mock_imagen.supported_actions = ["generateImages"]
    assert filter_candidate(mock_imagen) is None

    # Pro model
    mock_pro = MagicMock()
    mock_pro.name = "models/gemini-2.5-pro"
    mock_pro.supported_actions = ["generateContent"]
    assert filter_candidate(mock_pro) is None

    # Valid Flash Lite model
    mock_valid = MagicMock()
    mock_valid.name = "models/gemini-3.5-flash-lite"
    mock_valid.display_name = "Gemini 3.5 Flash Lite"
    mock_valid.supported_actions = ["generateContent"]
    cap = filter_candidate(mock_valid)
    assert cap is not None
    assert cap.model_id == "gemini-3.5-flash-lite"
    assert cap.is_lite is True
    assert cap.is_flash is True


# =====================================================================
# 6. Model Registry Cache Persistence & TTL Tests
# =====================================================================

def test_model_registry_cache_save_and_load():
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        cache_path = tf.name

    try:
        reg = ModelRegistry(cache_file=cache_path, ttl_s=3600)
        reg.last_discovery_time = time.time()
        reg.discovered_models = {
            "gemini-3.5-flash-lite": ModelCapability(model_id="gemini-3.5-flash-lite", display_name="Flash Lite 3.5", is_lite=True),
            "gemini-3.6-flash": ModelCapability(model_id="gemini-3.6-flash", display_name="Flash 3.6", is_flash=True),
        }
        reg.fallback_models = ["gemini-3.5-flash-lite", "gemini-3.6-flash"]
        reg.save_cache()

        # Load fresh registry from cache
        reg2 = ModelRegistry(cache_file=cache_path, ttl_s=3600)
        assert reg2.load_cache() is True
        assert "gemini-3.5-flash-lite" in reg2.get_fallback_models()
        assert "gemini-3.6-flash" in reg2.get_fallback_models()
    finally:
        if os.path.exists(cache_path):
            os.remove(cache_path)


def test_model_registry_ttl_expiration():
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        cache_path = tf.name

    try:
        reg = ModelRegistry(cache_file=cache_path, ttl_s=10)
        reg.last_discovery_time = time.time() - 100  # 100s ago > 10s TTL
        reg.discovered_models = {
            "gemini-3.5-flash-lite": ModelCapability(model_id="gemini-3.5-flash-lite", display_name="Flash Lite 3.5", is_lite=True),
        }
        reg.fallback_models = ["gemini-3.5-flash-lite"]
        reg.save_cache()

        # Cache is physically present but should not be valid
        reg2 = ModelRegistry(cache_file=cache_path, ttl_s=10)
        reg2.load_cache()
        assert reg2.is_cache_valid() is False
    finally:
        if os.path.exists(cache_path):
            os.remove(cache_path)


# =====================================================================
# 7. Targeted Fix Verification Tests (Fix 1, 2, 3)
# =====================================================================

def test_config_initialization_order_without_env():
    """Verify assistant.config imports safely without GEMINI_REGISTRY_FILE env override."""
    with patch.dict(os.environ):
        os.environ.pop("GEMINI_REGISTRY_FILE", None)
        from assistant import config
        expected = os.path.join(config.DATA_DIR, "gemini_model_registry.json")
        assert config.GEMINI_REGISTRY_FILE == expected


def test_auxiliary_workload_models_remove_dead_2_5_default():
    """Verify auxiliary defaults no longer point to dead gemini-2.5-flash-lite."""
    from assistant import config
    dead_model = "gemini-2.5-flash-lite"

    assert config.MEMORY_EXTRACTION_MODEL != dead_model
    assert config.BACKCHANNEL_MODEL != dead_model
    assert config.REALTIME_SUMMARIZER_MODEL != dead_model
    assert config.TOOLS_SELECTION_MODEL != dead_model
    assert config.TOOLS_RESPONSE_MODEL != dead_model
    assert config.DEST_RESOLVER_MODEL != dead_model


def test_auxiliary_workload_profile_selection():
    """Verify workload profiles return suitable models without hardcoded values."""
    from assistant.llm.gemini_registry import GeminiWorkloadProfile, ModelCapability, ModelRegistry
    reg = ModelRegistry()
    reg.discovered_models = {
        "gemini-3.5-flash-lite": ModelCapability(model_id="gemini-3.5-flash-lite", is_lite=True, is_flash=True),
        "gemini-3.6-flash": ModelCapability(model_id="gemini-3.6-flash", is_lite=False, is_flash=True),
    }
    reg.fallback_models = ["gemini-3.5-flash-lite", "gemini-3.6-flash"]

    # Background / Structured profiles should prefer the lite model
    assert reg.get_model_for_profile(GeminiWorkloadProfile.BACKGROUND_TEXT) == "gemini-3.5-flash-lite"
    assert reg.get_model_for_profile(GeminiWorkloadProfile.STRUCTURED_JSON) == "gemini-3.5-flash-lite"
    # Streaming / Low-latency prefer primary
    assert reg.get_model_for_profile(GeminiWorkloadProfile.LOW_LATENCY_TEXT) == reg.get_primary_model()


def test_single_key_404_does_not_globally_retire_model():
    """Verify a 404 on (Model A, Key 3) does NOT globally retire Model A."""
    from assistant.llm.gemini import GeminiClient
    from assistant.llm.gemini_keys import GeminiKeyManager
    from assistant.llm.gemini_registry import ModelRegistry

    manager = GeminiKeyManager(keys=["key1", "key2", "key3"], cooldown_s=60)
    registry = ModelRegistry()
    registry.primary_model = "gemini-flash-lite-latest"
    registry.fallback_models = ["gemini-3.5-flash-lite"]

    # Model A returns 404 on key 3
    manager.mark_model_unsupported("gemini-3.5-flash-lite", "key3")

    # Key 3 is unsupported for Model A
    assert manager.is_key_healthy_for_model("key3", "gemini-3.5-flash-lite") is False

    # Key 1 and Key 2 remain healthy for Model A
    assert manager.is_key_healthy_for_model("key1", "gemini-3.5-flash-lite") is True
    assert manager.is_key_healthy_for_model("key2", "gemini-3.5-flash-lite") is True

    # Not all keys are unsupported yet
    assert manager.is_model_unsupported_on_all_keys("gemini-3.5-flash-lite") is False

    # Model A is NOT globally retired in registry
    assert "gemini-3.5-flash-lite" not in registry.retired_models

    # Only when all 3 keys fail does is_model_unsupported_on_all_keys become True
    manager.mark_model_unsupported("gemini-3.5-flash-lite", "key1")
    manager.mark_model_unsupported("gemini-3.5-flash-lite", "key2")
    assert manager.is_model_unsupported_on_all_keys("gemini-3.5-flash-lite") is True

