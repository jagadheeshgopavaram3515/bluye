from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock, patch
from assistant.realtime.query import understand
from assistant.realtime.manager import RealTimeManager


def test_offer_rules_multilingual():
    for question in ["Dasara ki Yamaha showroom lo emanna R15S vandi mida offers unnaya?", "Yamaha showroomlo dasara offers emaina unnaya present?", "Yamaha discounts", "Is R15 available?", "Yamaha \u0c06\u0c2b\u0c30\u0c4d\u0c32\u0c41", "Yamaha \u0911\u092b\u0930"]:
        assert understand(question, datetime(2026,10,4)).requires_realtime, question


def test_rule_match_skips_gemini():
    client = Mock()
    assert RealTimeManager(client).needs_realtime("Yamaha Dasara offers")
    client.models.generate_content.assert_not_called()


def test_unmatched_questions_use_gemini_decision():
    client = Mock()
    manager = RealTimeManager(client)
    for decision, expected in [("SEARCH", True), ("NO_SEARCH", False)]:
        client.models.generate_content.return_value = SimpleNamespace(text=decision)
        assert manager.needs_realtime("Tell me about the newest showroom incentives") is expected
    assert client.models.generate_content.call_count == 2


def test_classifier_uses_fast_model_and_optional_thinking_budget():
    client = Mock()
    client.models.generate_content.return_value = SimpleNamespace(text="NO_SEARCH")
    manager = RealTimeManager(client)
    with patch("assistant.realtime.manager.config.REALTIME_INTENT_MODEL", "fast-model"), \
         patch("assistant.realtime.manager.config.REALTIME_INTENT_THINKING_BUDGET", "0"):
        manager.needs_realtime("Tell me about the newest showroom incentives")
    kwargs = client.models.generate_content.call_args.kwargs
    assert kwargs["model"] == "fast-model"
    assert kwargs["config"]["thinking_config"] == {"thinking_budget": 0}
    with patch("assistant.realtime.manager.config.REALTIME_INTENT_THINKING_BUDGET", ""):
        manager.needs_realtime("Tell me about the newest showroom incentives")
    assert "thinking_config" not in client.models.generate_content.call_args.kwargs["config"]


def test_classifier_failure_stays_in_conversation():
    client = Mock()
    client.models.generate_content.side_effect = RuntimeError("provider unavailable")
    assert not RealTimeManager(client).needs_realtime("Tell me about showroom incentives")


def test_disabled_realtime_skips_classifier():
    client = Mock()
    with patch("assistant.realtime.manager.config.REALTIME_ENABLED", False):
        assert not RealTimeManager(client).needs_realtime("Yamaha offers")
    client.models.generate_content.assert_not_called()


def test_classifier_timeout_does_not_force_search():
    client = Mock()
    with patch("assistant.realtime.manager._bounded_call", side_effect=TimeoutError):
        assert not RealTimeManager(client).needs_realtime("Bluetooth okavela bikes ki AI integrate cheskoni personality teskoni matladte ela untundi?")


def test_classifier_invalid_response_does_not_force_search():
    client = Mock()
    client.models.generate_content.return_value = SimpleNamespace(text="uncertain")
    assert not RealTimeManager(client).needs_realtime("hello there")
