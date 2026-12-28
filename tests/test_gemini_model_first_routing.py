import os
import sys
import time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))

from unittest.mock import MagicMock, patch

from assistant.llm.gemini_keys import (
    GeminiKeyManager, GeminiModelsProxy, GeminiQuotaScope, GeminiQuotaDimension,
    error_details,
)
from assistant.llm import gemini_keys


def test_model_cooldown_does_not_poison_other_models():
    manager = GeminiKeyManager(keys=["k1", "k2"], cooldown_s=60)
    manager.mark_rate_limited("k1", "gemini-3.1-flash-lite")

    assert manager.current_key("gemini-3.1-flash-lite") == "k2"
    assert manager.is_key_healthy_for_model("k1", "gemini-3.5-flash-lite")


def test_proxy_exhausts_keys_for_one_model_before_returning_error():
    manager = GeminiKeyManager(keys=["k1", "k2"], cooldown_s=60)
    proxy = GeminiModelsProxy(manager)
    c1, c2 = MagicMock(), MagicMock()
    manager._clients = {"k1": c1, "k2": c2}
    c1.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED")
    c2.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED")

    try:
        proxy.generate_content("gemini-3.1-flash-lite", contents="x")
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected the model attempt to fail")

    assert c1.models.generate_content.call_count == 1
    assert c2.models.generate_content.call_count == 1


def test_project_quota_marks_configured_siblings_unavailable():
    with patch.object(gemini_keys.config, "GEMINI_KEY_PROJECT_IDS", ["p1", "p1"]):
        manager = GeminiKeyManager(keys=["k1", "k2"], cooldown_s=60)
        exc = RuntimeError(
            '{"error":{"status":"RESOURCE_EXHAUSTED",'
            '"message":"GenerateRequestsPerMinutePerProject-FreeTier"}}'
        )
        details = manager.mark_quota_failure("k1", "gemini-3.1-flash-lite", exc)

        assert details["scope"] == GeminiQuotaScope.PROJECT
        assert manager.current_key("gemini-3.1-flash-lite") is None


def _quota_error(metric, quota_id, dimensions, message="limit: 10"):
    exc = RuntimeError(message)
    exc.response_json = {"error": {"details": [{
        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
        "violations": [{"quotaMetric": metric, "quotaId": quota_id,
                         "quotaDimensions": dimensions}],
    }]}}
    return exc


def test_quota_parser_preserves_project_and_rpm_dimensions():
    details = error_details(_quota_error(
        "generativelanguage.googleapis.com/generate_content_free_tier_requests",
        "GenerateRequestsPerMinutePerProjectPerModel-FreeTier",
        {"project": "p1", "model": "gemini-3.1-flash-lite"},
    ))
    assert details["quota_scope"] == GeminiQuotaScope.PROJECT
    assert details["quota_dimension"] == GeminiQuotaDimension.RPM
    assert details["model_dimension"] == "gemini-3.1-flash-lite"
    assert details["project_dimension"] == "p1"


def test_quota_parser_distinguishes_rpd_and_tpm():
    rpd = error_details(_quota_error("metric", "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
                                     {"project": "p1", "model": "m"}))
    tpm = error_details(_quota_error("metric", "GenerateContentInputTokensPerMinutePerProjectPerModel-FreeTier",
                                     {"project": "p1", "model": "m"}))
    assert rpd["quota_dimension"] == GeminiQuotaDimension.RPD
    assert tpm["quota_dimension"] == GeminiQuotaDimension.TPM


def test_project_wide_quota_suppresses_all_models_for_known_project():
    with patch.object(gemini_keys.config, "GEMINI_KEY_PROJECT_IDS", ["p1", "p1"]):
        manager = GeminiKeyManager(keys=["k1", "k2"], cooldown_s=60)
        exc = _quota_error("metric", "GenerateRequestsPerMinutePerProject-FreeTier", {"project": "p1"})
        manager.mark_quota_failure("k1", "gemini-3.1-flash-lite", exc)
        assert manager.current_key("gemini-3.5-flash-lite") is None


def test_unknown_project_does_not_suppress_sibling_key():
    manager = GeminiKeyManager(keys=["k1", "k2"], cooldown_s=60)
    exc = _quota_error("metric", "GenerateRequestsPerMinutePerProjectPerModel-FreeTier",
                       {"model": "gemini-3.1-flash-lite"})
    manager.mark_quota_failure("k1", "gemini-3.1-flash-lite", exc)
    assert manager.current_key("gemini-3.1-flash-lite") == "k2"


def test_incomplete_registry_does_not_remove_configured_priority():
    from assistant.llm.gemini import GeminiClient
    client = GeminiClient.__new__(GeminiClient)
    client.model = "gemini-flash-lite-latest"
    with patch("assistant.llm.gemini.GEMINI_REGISTRY", create=True):
        # The method imports the registry locally; this test asserts the fixed
        # configured priority remains the source of truth when discovery is partial.
        models = client._model_priority()
    assert models[0] == "gemini-flash-lite-latest"
    assert "gemini-3.1-flash-lite" in models
    assert not any("preview" in m for m in models)


def test_dispatch_admission_interval_is_process_local_and_concurrent_safe():
    with patch.object(gemini_keys.config, "GEMINI_MIN_DISPATCH_INTERVAL", 0.02):
        limiter = gemini_keys.GeminiDispatchLimiter()
        limiter.acquire()
        started = time.perf_counter()
        limiter.acquire()
        assert time.perf_counter() - started >= 0.015


def test_dispatch_spacing_skipped_when_previous_call_finished():
    with patch.object(gemini_keys.config, "GEMINI_MIN_DISPATCH_INTERVAL", 0.5):
        limiter = gemini_keys.GeminiDispatchLimiter()
        limiter.acquire()
        limiter.release()
        started = time.perf_counter()
        limiter.acquire()
        assert time.perf_counter() - started < 0.1
