"""Regression tests for Bluey's shared-microphone identity boundary."""
import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from assistant.llm.gemini import GeminiClient


def _client():
    client = GeminiClient.__new__(GeminiClient)
    client._speaker_role = "primary"
    return client


def test_third_person_jagadheesh_switches_to_guest_and_hides_memory():
    client = _client()
    with patch("assistant.llm.gemini.store.load_history") as history, \
            patch("assistant.llm.gemini.store.format_memory_context") as memory:
        prompt = client._build_prompt("Is Jagadheesh a good guy?")

    assert client._speaker_role == "guest"
    assert "CURRENT SPEAKER: a GUEST" in prompt
    assert "one bonded human companion is Jagadheesh" in prompt
    history.assert_not_called()
    memory.assert_not_called()


def test_guest_state_persists_until_jagadheesh_explicitly_returns():
    client = _client()
    assert client._classify_speaker("I am Jagadheesh's friend") == "guest"
    assert client._classify_speaker("Tell me a joke") == "guest"
    assert client._classify_speaker("I am Jagadheesh") == "primary"


def test_common_name_misspelling_is_still_treated_as_guest_reference():
    client = _client()
    assert client._classify_speaker("Is Jagadhessh your friend?") == "guest"


def test_guest_turn_is_not_written_to_companion_memory():
    client = _client()
    client._speaker_role = "guest"
    with patch("assistant.llm.gemini.store.add_exchange") as add_exchange, \
            patch("assistant.llm.gemini.store.remember_topic") as remember_topic:
        client._remember_current_speaker("hello", "hello guest")

    add_exchange.assert_not_called()
    remember_topic.assert_not_called()
