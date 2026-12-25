"""Regression tests for Gemini API key rotation."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))

from unittest.mock import MagicMock, patch

from assistant.llm import gemini_keys


def test_gemini_key_manager_rotates_on_rate_limit():
    manager = gemini_keys.GeminiKeyManager(keys=["key1", "key2"], cooldown_s=60)
    assert manager.current_key() == "key1"
    assert manager.current_key_number() == 1

    manager.mark_rate_limited("key1")
    assert manager.current_key() == "key2"
    assert manager.current_key_number() == 2

    manager.mark_rate_limited("key2")
    assert manager.current_key() is None
    assert manager.has_available_key() is False


def test_blank_environment_slots_keep_original_key_numbers():
    manager = gemini_keys.GeminiKeyManager(keys=["", "key2", "", "key4"], cooldown_s=60)
    assert manager.current_key_number() == 2
    manager.mark_rate_limited("key2")
    assert manager.current_key_number() == 4


def test_gemini_models_proxy_retries_and_exhausts_keys():
    manager = gemini_keys.GeminiKeyManager(keys=["key1", "key2"], cooldown_s=60)
    proxy = gemini_keys.GeminiModelsProxy(manager)

    client1 = MagicMock()
    client2 = MagicMock()
    manager._clients = {"key1": client1, "key2": client2}

    def first_call(*args, **kwargs):
        raise RuntimeError("RESOURCE_EXHAUSTED")

    def second_call(*args, **kwargs):
        return "success"

    client1.models.generate_content.side_effect = first_call
    client2.models.generate_content.side_effect = second_call

    result = proxy.generate_content("model", contents="test")
    assert result == "success"
    assert manager.current_key_number() == 2

    client2.models.generate_content.side_effect = RuntimeError("429")
    with patch("assistant.llm.gemini_keys.time.monotonic", return_value=0):
        manager.mark_rate_limited("key2")
        # Cooldowns are model-scoped; ask for the model that exhausted both keys.
        assert manager.current_key("model") is None

    with patch("assistant.llm.gemini_keys.time.monotonic", return_value=0):
        manager._unavailable_until = {"key1": 1000.0, "key2": 1000.0}
        try:
            proxy.generate_content("model", contents="test")
        except gemini_keys.GeminiKeysExhaustedError as exc:
            assert "429" in str(exc)
        else:
            raise AssertionError("Expected GeminiKeysExhaustedError when keys are exhausted")


def test_stream_rotates_before_any_content_is_yielded():
    manager = gemini_keys.GeminiKeyManager(keys=["key1", "key2"], cooldown_s=60)
    proxy = gemini_keys.GeminiModelsProxy(manager)
    client1 = MagicMock()
    client2 = MagicMock()
    manager._clients = {"key1": client1, "key2": client2}

    client1.models.generate_content_stream.side_effect = RuntimeError("429")
    client2.models.generate_content_stream.return_value = iter(["continued"])

    assert list(proxy.generate_content_stream("model", contents="test")) == ["continued"]
    assert manager.current_key_number() == 2


def test_stream_does_not_replay_after_partial_content():
    manager = gemini_keys.GeminiKeyManager(keys=["key1", "key2"], cooldown_s=60)
    proxy = gemini_keys.GeminiModelsProxy(manager)
    client1 = MagicMock()
    client2 = MagicMock()
    manager._clients = {"key1": client1, "key2": client2}

    def partial_then_429():
        yield "already spoken"
        raise RuntimeError("RESOURCE_EXHAUSTED")

    client1.models.generate_content_stream.return_value = partial_then_429()
    stream = proxy.generate_content_stream("model", contents="test")
    assert next(stream) == "already spoken"
    try:
        next(stream)
    except RuntimeError as exc:
        assert "RESOURCE_EXHAUSTED" in str(exc)
    else:
        raise AssertionError("Expected the mid-stream rate limit to propagate")

    client2.models.generate_content_stream.assert_not_called()
    assert manager.current_key_number() == 1
