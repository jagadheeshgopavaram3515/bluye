import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))

from assistant.emotion.controller import EmotionalController, EmotionalDecision
from assistant.llm.interpretation import GeminiInterpretation
from assistant.understanding.engine import InputUnderstandingEngine


def gi(**kwargs):
    values = dict(confidence=0.9)
    values.update(kwargs)
    return GeminiInterpretation(**values)


def test_technical_question_is_neutral_and_has_no_reaction():
    d = EmotionalController().decide(gi(intent="EXPLANATION", user_affect="CURIOUS", assistant_stance="CURIOUS"), user_text="Explain Python dictionaries")
    assert d.reaction == "NONE"
    assert d.emotion == "CURIOUS"
    assert d.voice_style == "CURIOUS"


def test_happiness_and_excitement_are_measured():
    d = EmotionalController().decide(gi(intent="CASUAL_CHAT", user_affect="HAPPY"), user_text="My project finally works!")
    assert d.emotion == "HAPPY"
    assert d.intensity == 2


def test_frustration_and_anger_do_not_transfer_to_blueye():
    c = EmotionalController()
    assert c.decide(gi(intent="VENTING", user_affect="FRUSTRATED", assistant_stance="CALM")).reaction == "NONE"
    assert c.decide(gi(intent="VENTING", user_affect="ANGRY", assistant_stance="CALM")).emotion == "SUPPORTIVE"


def test_sadness_is_sympathetic_without_reaction():
    d = EmotionalController().decide(gi(intent="VENTING", user_affect="DISAPPOINTED", assistant_stance="SUPPORTIVE"))
    assert (d.emotion, d.reaction, d.voice_style) == ("SYMPATHETIC", "NONE", "SOFT")


def test_teasing_can_produce_mock_annoyed():
    d = EmotionalController().decide(gi(intent="TEASING", user_affect="PLAYFUL"), user_text="You are getting dumber 😂")
    assert d.emotion == "PLAYFUL"
    assert d.reaction == "MOCK_ANNOYED"


def test_humour_can_laugh():
    d = EmotionalController().decide(gi(intent="HUMOUR", user_affect="HUMOUR"), user_text="That was genuinely funny")
    assert d.reaction == "LAUGH"


def test_food_requires_explicit_sharing_context():
    c = EmotionalController()
    ordinary = c.decide(gi(intent="CASUAL_CHAT", user_affect="NEUTRAL"), user_text="I bought biryani")
    shared = c.decide(gi(intent="CASUAL_CHAT", user_affect="PLAYFUL"), user_text="I'm eating biryani, wish you could have some")
    assert ordinary.reaction == "NONE"
    assert shared.reaction == "HUNGRY"


def test_direct_hunger_questions_can_trigger_hunger_reaction():
    c = EmotionalController()
    d = c.decide(gi(intent="CASUAL_CHAT", user_affect="NEUTRAL"), user_text="Are you hungry?")
    assert d.reaction == "HUNGRY"


def test_explicit_food_offer_survives_low_local_confidence():
    c = EmotionalController()
    d = c.decide(None, user_text="I'm having some biryani. Do you want some?")
    assert d.reaction == "HUNGRY"


def test_missing_and_invalid_inputs_are_safe():
    c = EmotionalController()
    assert c.decide(None).reaction == "NONE"
    assert c.decide(gi(confidence=0.2, user_affect="UNKNOWN")).emotion == "NEUTRAL"
    try:
        EmotionalDecision(emotion="INVALID")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid decision label was accepted")


def test_low_confidence_favours_no_reaction():
    d = EmotionalController().decide(gi(intent="TEASING", user_affect="PLAYFUL", confidence=0.3))
    assert d.reaction == "NONE"
    assert d.intensity == 0


def test_repeated_reaction_is_suppressed():
    c = EmotionalController()
    first = c.decide(gi(intent="HUMOUR", user_affect="HUMOUR"))
    second = c.decide(gi(intent="HUMOUR", user_affect="HUMOUR"))
    assert first.reaction == "LAUGH"
    assert second.reaction == "NONE"


def test_different_reaction_can_follow_previous_one():
    c = EmotionalController()
    c.decide(gi(intent="HUMOUR", user_affect="HUMOUR"))
    d = c.decide(gi(intent="TEASING", user_affect="PLAYFUL"))
    assert d.reaction == "MOCK_ANNOYED"


def test_context_engine_can_feed_controller_without_history_loading():
    local = InputUnderstandingEngine().interpret("Finally, it works!", [])
    d = EmotionalController().decide(gi(intent="CASUAL_CHAT", user_affect="RELIEVED"), local, "Finally, it works!")
    assert d.emotion == "HAPPY"


def test_serialization_is_json_ready():
    d = EmotionalController().decide(gi(intent="INFORMATION", user_affect="NEUTRAL"))
    payload = d.to_dict()
    assert payload["reaction"] == "NONE"
    assert payload["decision_source"] == "LOCAL_CONTROLLER"


def test_neutral_and_sarcasm_do_not_react():
    d = EmotionalController().decide(gi(intent="VENTING", user_affect="FRUSTRATED", assistant_stance="CALM"), user_text="Wow, another error. Amazing.")
    assert d.reaction == "NONE"


def test_unicode_and_telugu_text_do_not_crash():
    d = EmotionalController().decide(gi(intent="CASUAL_CHAT", user_affect="UNKNOWN", confidence=0.2), user_text="Bro chala try chesa 😂")
    assert d.reaction == "NONE"


def test_multilingual_humour_and_distress_follow_same_safety_policy():
    engine = InputUnderstandingEngine()
    local_humour = engine.interpret("Yaar, kya funny joke hai!")
    laugh = EmotionalController().decide(
        gi(intent="HUMOUR", user_affect="HUMOUR"), local_humour,
        "Yaar, kya funny joke hai!"
    )
    assert laugh.reaction == "LAUGH"

    local_distress = engine.interpret("Mujhe bahut gussa aa raha hai.")
    distress = EmotionalController().decide(
        gi(intent="VENTING", user_affect="ANGRY", assistant_stance="CALM"),
        local_distress, "Mujhe bahut gussa aa raha hai."
    )
    assert distress.reaction == "NONE"
    assert distress.emotion == "SUPPORTIVE"


def test_telugu_and_hindi_hunger_questions_and_offers():
    positive = (
        "\u0c0f\u0c2e\u0c3f \u0c0f\u0c02\u0c1f\u0c3f \u0c15\u0c47\u0c2e\u0c28\u0c4d\u0c28 \u0c06\u0c15\u0c32\u0c47\u0c38\u0c4d\u0c24\u0c41\u0c02\u0c26\u0c3e",
        "\u0c06\u0c15\u0c32\u0c3f \u0c35\u0c47\u0c38\u0c4d\u0c24\u0c41\u0c02\u0c26\u0c3e?",
        "\u0c28\u0c40\u0c15\u0c41 \u0c2c\u0c3f\u0c30\u0c4d\u0c2f\u0c3e\u0c28\u0c40 \u0c15\u0c3e\u0c35\u0c3e\u0c32\u0c3e?",
        "Neeku aakalesthundha?",
        "Biryani tintava?",
        "\u0915\u094d\u092f\u093e \u0924\u0941\u092e\u094d\u0939\u0947\u0902 \u092d\u0942\u0916 \u0932\u0917\u0940 \u0939\u0948?",
        "\u0916\u093e\u0928\u093e \u0916\u093e\u0913\u0917\u0947?",
        "\u092c\u093f\u0930\u092f\u093e\u0928\u0940 \u091a\u093e\u0939\u093f\u090f \u0915\u094d\u092f\u093e?",
        "Tumhe bhookh lagi hai kya?",
        "Khana khaoge?",
    )
    for text in positive:
        d = EmotionalController().decide(gi(intent="CASUAL_CHAT", user_affect="NEUTRAL"), user_text=text)
        assert d.reaction == "HUNGRY", f"expected HUNGRY for {text!r}, got {d}"

    non_directed = (
        "\u0c28\u0c3e\u0c15\u0c41 \u0c06\u0c15\u0c32\u0c47\u0c38\u0c4d\u0c24\u0c41\u0c02\u0c26\u0c3f",
        "\u092e\u0941\u091d\u0947 \u092c\u0939\u0941\u0924 \u092d\u0942\u0916 \u0932\u0917\u0940 \u0939\u0948",
        "\u0c28\u0c47\u0c28\u0c41 \u0c2c\u0c3f\u0c30\u0c4d\u0c2f\u0c3e\u0c28\u0c40 \u0c24\u0c3f\u0c02\u0c1f\u0c41\u0c28\u0c4d\u0c28\u0c3e\u0c28\u0c41",
        "\u092e\u0948\u0902\u0928\u0947 \u092c\u093f\u0930\u092f\u093e\u0928\u0940 \u0916\u093e\u0908",
    )
    for text in non_directed:
        d = EmotionalController().decide(gi(intent="CASUAL_CHAT", user_affect="NEUTRAL"), user_text=text)
        assert d.reaction == "NONE", f"expected NONE for {text!r}, got {d}"


def test_reaction_suppression_resets_after_none_turns():
    c = EmotionalController()
    assert c.decide(gi(intent="HUMOUR", user_affect="HUMOUR")).reaction == "LAUGH"
    # Immediate consecutive identical reaction is suppressed
    assert c.decide(gi(intent="HUMOUR", user_affect="HUMOUR")).reaction == "NONE"
    # Ordinary conversation (NONE) resets suppression, so next LAUGH succeeds
    assert c.decide(gi(intent="INFORMATION", user_affect="CURIOUS"), user_text="What is Python?").reaction == "NONE"
    assert c.decide(gi(intent="HUMOUR", user_affect="HUMOUR")).reaction == "LAUGH"

    # HUNGRY -> NONE -> HUNGRY
    assert c.decide(gi(intent="CASUAL_CHAT", user_affect="NEUTRAL"), user_text="Are you hungry?").reaction == "HUNGRY"
    assert c.decide(gi(intent="INFORMATION", user_affect="CURIOUS"), user_text="Tell me a fact").reaction == "NONE"
    assert c.decide(gi(intent="CASUAL_CHAT", user_affect="NEUTRAL"), user_text="\u0c28\u0c40\u0c15\u0c41 \u0c06\u0c15\u0c32\u0c3f \u0c09\u0c02\u0c26\u0c3e?").reaction == "HUNGRY"


def test_stage3_accepts_safe_stage2_candidates_and_blocks_distress():
    c = EmotionalController()
    # Live STT split / ASK_INFORMATION + Stage 2 HUNGRY -> Stage 3 honors HUNGRY
    d = c.decide(
        gi(intent="OTHER", user_affect="UNKNOWN", reaction_candidate="HUNGRY", confidence=0.9),
        InputUnderstandingEngine().interpret("\u0c06 \u0c15\u0c32\u0c47\u0c38\u0c4d\u0c24\u0c41\u0c28\u0c4d\u0c28\u0c3e\u0c35\u0c4d \u0c32\u0c4b\u0c2f\u0c47 \u0c28\u0c40\u0c15\u0c41?"),
        "\u0c06 \u0c15\u0c32\u0c47\u0c38\u0c4d\u0c24\u0c41\u0c28\u0c4d\u0c28\u0c3e\u0c35\u0c4d \u0c32\u0c4b\u0c2f\u0c47 \u0c28\u0c40\u0c15\u0c41?",
    )
    assert d.reaction == "HUNGRY"

    # Low-confidence Stage 2 reaction is not blindly accepted
    low = c.decide(gi(intent="CASUAL_CHAT", user_affect="NEUTRAL", reaction_candidate="LAUGH", confidence=0.4))
    assert low.reaction == "NONE"

    # Distress safeguards override Stage 2 reactions
    for text, affect in (
        ("\u092e\u0941\u091d\u0947 \u092c\u0939\u0941\u0924 \u0917\u0941\u0938\u094d\u0938\u093e \u0906 \u0930\u0939\u093e \u0939\u0948\u0964", "ANGRY"),
        ("\u0c28\u0c3e\u0c15\u0c41 \u0c1a\u0c3e\u0c32\u0c3e \u0c2c\u0c3e\u0c27\u0c17\u0c3e \u0c09\u0c02\u0c26\u0c3f.", "SAD"),
    ):
        local = InputUnderstandingEngine().interpret(text)
        blocked = c.decide(
            gi(intent="VENTING", user_affect=affect, assistant_stance="SUPPORTIVE", reaction_candidate="LAUGH", confidence=0.95),
            local,
            text,
        )
        assert blocked.reaction == "NONE"
