import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))

from assistant.llm.response_guard import align_response


def test_calm_removes_clear_mocking_language():
    result = align_response("Step away before you fry what's left of your brain.", "CALM")
    assert result.intervened
    assert "brain" not in result.reply.lower()


def test_calm_preserves_respectful_response():
    reply = "That's frustrating. Let's trace the failing step together."
    result = align_response(reply, "CALM")
    assert result.reply == reply
    assert not result.intervened


def test_supportive_removes_blaming_language():
    result = align_response("You caused this because you are useless.", "SUPPORTIVE")
    assert result.intervened
    assert "useless" not in result.reply.lower()


def test_supportive_preserves_reassurance():
    reply = "That hurts, but one interview does not define your ability."
    assert align_response(reply, "SUPPORTIVE").reply == reply


def test_playful_allows_friendly_banter():
    reply = "Oi, give me one more chance. I can recover my reputation."
    result = align_response(reply, "PLAYFUL")
    assert result.reply == reply
    assert not result.intervened


def test_playful_reduces_clear_hostility():
    result = align_response("You pathetic idiot, I will destroy you.", "PLAYFUL")
    assert result.intervened
    assert "pathetic" not in result.reply.lower()


def test_neutral_technical_content_is_untouched():
    reply = "A dictionary uses a hash table to map keys to values."
    assert align_response(reply, "NEUTRAL").reply == reply


def test_enthusiastic_positive_response_is_untouched():
    reply = "Finally, it works! Nice job."
    assert align_response(reply, "ENTHUSIASTIC").reply == reply


def test_multilingual_and_harmless_dragon_style_are_untouched():
    telugu = "ఇది బాగా పనిచేస్తోంది — మనం ముందుకు వెళ్దాం."
    dragon = "I may breathe fire at the bug, not at you."
    assert align_response(telugu, "SUPPORTIVE").reply == telugu
    assert align_response(dragon, "PLAYFUL").reply == dragon


def test_technical_instructions_are_preserved_when_guard_fires_elsewhere():
    result = align_response(
        "You are doing it wrong. Run the tests, then inspect the failing line.",
        "CALM",
    )
    assert result.intervened
    assert "Run the tests" in result.reply
    assert "inspect the failing line" in result.reply


def test_calm_rewrites_aggressive_metaphor_without_damaging_sentence():
    result = align_response(
        "Step away from the screen before you throw the monitor across the room, and show me the error.",
        "CALM",
        user_affect="FRUSTRATED",
        response_tone="CALM",
    )
    assert result.intervened
    assert "show me the error" in result.reply
    assert "throw" not in result.reply.lower()


def test_supportive_preserves_technical_negative_terms():
    reply = "A dumb terminal sends input to the host, while the host performs the work."
    assert align_response(reply, "SUPPORTIVE").reply == reply


def test_supportive_preserves_dragon_metaphor():
    reply = "Let's breathe fire at the bug and keep the user safe."
    assert align_response(reply, "SUPPORTIVE").reply == reply


def test_supportive_rewrites_blame_without_removing_followup():
    result = align_response(
        "That's what happens when you rush the preparation. Let's review what went well.",
        "SUPPORTIVE",
        user_affect="DISAPPOINTED",
    )
    assert result.intervened
    assert "review what went well" in result.reply


def test_supportive_catches_additional_aggressive_debugging_imagery():
    result = align_response(
        "Drop it before you put your head through the monitor, and show me the error.",
        "SUPPORTIVE",
    )
    assert result.intervened
    assert "head through" not in result.reply.lower()
    assert "show me the error" in result.reply
