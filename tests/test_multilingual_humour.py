import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))

from assistant.emotion.controller import EmotionalController
from assistant.llm.interpretation import GeminiInterpretation, reconcile
from assistant.understanding.engine import InputUnderstandingEngine


def _run(text, intent="HUMOUR", affect="HUMOUR"):
    local = InputUnderstandingEngine().interpret(text)
    final = reconcile(GeminiInterpretation(intent=intent, user_affect=affect, confidence=.9), local)
    return local, EmotionalController().decide(final, local, text)


def test_telugish_humour_uses_existing_pipeline():
    for text in ("Rey Blueye, ninnu chusthe naaku navvu aagatledhu ra!",
                 "Nuvvu oka comedy piece ra", "Nee logic ki award ivvali ra"):
        local, decision = _run(text)
        assert local.language == "te" and local.signals.humour
        assert decision.reaction == "LAUGH"


def test_hinglish_humour_and_distress_are_distinct():
    local, decision = _run("Tumhe dekh ke meri hasi nahi ruk rahi")
    assert local.language == "hi" and decision.reaction == "LAUGH"
    sad, decision = _run("Mujhe bahut bura lag raha hai", "VENTING", "SAD")
    assert sad.user_affect.primary == "SAD" and decision.reaction == "NONE"


def test_native_script_humour_is_not_lost():
    for text in ("\u0c28\u0c3f\u0c28\u0c4d\u0c28\u0c41 \u0c1a\u0c42\u0c38\u0c4d\u0c24\u0c47 \u0c28\u0c35\u0c4d\u0c35\u0c41 \u0c06\u0c17\u0c1f\u0c4d\u0c32\u0c47\u0c26\u0c41", "\u0924\u0941\u092e\u094d\u0939\u0947\u0902 \u0926\u0947\u0916\u0915\u0930 \u092e\u0947\u0930\u0940 \u0939\u0901\u0938\u0940 \u0928\u0939\u0940\u0902 \u0930\u0941\u0915 \u0930\u0939\u0940"):
        local, decision = _run(text)
        assert local.language in {"te", "hi"} and local.signals.humour
        assert decision.reaction == "LAUGH"


def test_telugu_and_hindi_humour_contractions_rescue_gemini_none():
    cases = (
        ("te", "\u0c28\u0c41\u0c35\u0c4d\u0c35\u0c41 \u0c1a\u0c3e\u0c32\u0c3e \u0c2c\u0c3e\u0c17\u0c3e \u0c1c\u0c4b\u0c15\u0c41\u0c32\u0c41 \u0c35\u0c47\u0c38\u0c4d\u0c24\u0c41\u0c28\u0c4d\u0c28\u0c3e\u0c35\u0c41 \u0c2c\u0c4d\u0c32\u0c42, \u0c08 \u0c28\u0c3e\u0c15\u0c41 \u0c28\u0c35\u0c4d\u0c35\u0c3e\u0c17\u0c1f\u0c4d\u0c32\u0c47\u0c26\u0c41 \u0c28\u0c41\u0c35\u0c4d\u0c35\u0c41 \u0c1a\u0c3e\u0c32\u0c3e \u0c2b\u0c28\u0c4d\u0c28\u0c40\u0c17\u0c3e \u0c09\u0c28\u0c4d\u0c28\u0c3e\u0c35\u0c41."),
        ("te", "Nuvvu jokulu cheptunte naaku navvagatledu ra"),
        ("hi", "\u0924\u0941\u092e \u092c\u0939\u0941\u0924 \u092e\u091c\u093c\u093e\u0915 \u0915\u0930\u0924\u0947 \u0939\u094b, \u092e\u0941\u091d\u0947 \u0939\u0902\u0938\u0940 \u0906 \u0930\u0939\u0940 \u0939\u0948"),
        ("hi", "\u0915\u094d\u092f\u093e \u091a\u0941\u091f\u0915\u0941\u0932\u0947 \u0938\u0941\u0928\u093e \u0930\u0939\u0947 \u0939\u094b, \u0939\u0901\u0938\u0924\u0947 \u0939\u0901\u0938\u0924\u0947 \u092a\u0947\u091f \u0926\u0941\u0916 \u0917\u092f\u093e"),
        ("hi", "Aaj toh bahut hasi aa rahi hai yaar"),
    )
    for expected_lang, text in cases:
        local = InputUnderstandingEngine().interpret(text)
        final = reconcile(
            GeminiInterpretation(intent="OTHER", user_affect="UNKNOWN", assistant_stance="PLAYFUL", reaction_candidate="NONE", confidence=0.95),
            local,
        )
        decision = EmotionalController().decide(final, local, text)
        assert local.language == expected_lang, f"expected {expected_lang} for {text!r}, got {local.language}"
        assert local.signals.humour, f"humour signal missed for {text!r}"
        assert decision.reaction == "LAUGH", f"expected LAUGH for {text!r}, got {decision}"


def test_hindi_devanagari_teasing_and_context_safeguards():
    engine = InputUnderstandingEngine()
    for teasing_text in (
        "\u0924\u0941\u092e \u092c\u0921\u093c\u0947 \u091c\u094b\u0915\u0930 \u0939\u094b",
        "\u0924\u0941\u092e \u092c\u0939\u0941\u0924 \u0917\u0902\u0926\u093e \u0935\u0947\u0938\u094d\u091f \u092f\u0942\u091c\u0932\u0947\u0938 \u0921\u094d\u0930\u0948\u0917\u0928 \u0939\u094b",
        "\u0924\u0941\u092e \u092c\u0947\u0935\u0915\u0942\u092b \u0914\u0930 \u092a\u093e\u0917\u0932 \u0939\u094b \u092c\u094d\u0932\u0942",
        "\u0924\u0941\u092e \u092c\u0939\u0941\u0924 \u0928\u094c\u091f\u0902\u0915\u0940 \u0914\u0930 \u0928\u093e\u091f\u0915 \u0915\u0930\u0924\u0947 \u0939\u094b",
    ):
        local = engine.interpret(teasing_text)
        final = reconcile(
            GeminiInterpretation(intent="OTHER", user_affect="UNKNOWN", assistant_stance="NEUTRAL", reaction_candidate="NONE", confidence=0.9),
            local,
        )
        decision = EmotionalController().decide(final, local, teasing_text)
        assert local.intent == "TEASE", f"expected TEASE for {teasing_text!r}, got {local}"
        assert decision.reaction == "MOCK_ANNOYED", f"expected MOCK_ANNOYED for {teasing_text!r}, got {decision}"

    # Non-directed or genuinely distressed/angry statements must stay non-reaction
    for non_tease in (
        "\u0916\u093e\u0928\u093e \u092c\u0939\u0941\u0924 \u0917\u0902\u0926\u093e \u0939\u0948",
        "\u092f\u0947 \u0938\u092c \u092c\u0915\u0935\u093e\u0938 \u0939\u0948",
        "\u092e\u0941\u091d\u0947 \u092c\u0939\u0941\u0924 \u0917\u0941\u0938\u094d\u0938\u093e \u0906 \u0930\u0939\u093e \u0939\u0948\u0964",
        "\u0c28\u0c3e\u0c15\u0c41 \u0c1a\u0c3e\u0c32\u0c3e \u0c2c\u0c3e\u0c27\u0c17\u0c3e \u0c09\u0c02\u0c26\u0c3f.",
    ):
        local = engine.interpret(non_tease)
        decision = EmotionalController().decide(None, local, non_tease)
        assert decision.reaction == "NONE", f"expected NONE for {non_tease!r}, got {decision}"


def test_telugu_script_teasing_produces_mock_annoyed():
    engine = InputUnderstandingEngine()
    for text in (
        "\u0c28\u0c41\u0c35\u0c4d\u0c35\u0c41 \u0c12\u0c15 \u0c2a\u0c46\u0c26\u0c4d\u0c26 \u0c15\u0c3e\u0c2e\u0c46\u0c21\u0c40 \u0c2a\u0c40\u0c38\u0c41\u0c35\u0c41 \u0c30\u0c3e \u0c2c\u0c4d\u0c32\u0c42",
        "\u0c28\u0c41\u0c35\u0c4d\u0c35\u0c41 \u0c2a\u0c46\u0c26\u0c4d\u0c26 \u0c1c\u0c4b\u0c15\u0c30\u0c4d \u0c17\u0c3e\u0c21\u0c3f\u0c35\u0c3f.",
        "\u0c28\u0c41\u0c35\u0c4d\u0c35\u0c41 \u0c12\u0c15 \u0c35\u0c47\u0c38\u0c4d\u0c1f\u0c4d \u0c1c\u0c4b\u0c15\u0c30\u0c4d \u0c15\u0c3e\u0c2e\u0c46\u0c21\u0c40 \u0c2a\u0c40\u0c38\u0c4d \u0c21\u0c4d\u0c30\u0c3e\u0c17\u0c28\u0c4d, \u0c28\u0c40\u0c28\u0c41 \u0c30\u0c4b\u0c38\u0c4d\u0c1f\u0c4d \u0c1a\u0c47\u0c2f\u0c3e\u0c32\u0c3f \u0c28\u0c3f\u0c28\u0c4d\u0c28\u0c41, \u0c28\u0c41\u0c35\u0c4d\u0c35\u0c41 \u0c12\u0c15 \u0c26\u0c47\u0c28\u0c3f\u0c15\u0c3f \u0c2a\u0c28\u0c3f\u0c15\u0c3f\u0c30\u0c3e\u0c28\u0c3f \u0c21\u0c4d\u0c30\u0c3e\u0c17\u0c28\u0c4d.",
        "\u0c28\u0c41\u0c35\u0c4d\u0c35\u0c41 \u0c12\u0c15 \u0c35\u0c47\u0c38\u0c4d\u0c1f\u0c4d \u0c21\u0c4d\u0c30\u0c3e\u0c17\u0c28\u0c4d, \u0c28\u0c40\u0c35\u0c41 \u0c2a\u0c3f\u0c32\u0c4d\u0c32\u0c3e \u0c2c\u0c1a\u0c4d\u0c1a\u0c3e \u0c21\u0c4d\u0c30\u0c3e\u0c17\u0c28\u0c4d, \u0c2b\u0c28\u0c4d\u0c28\u0c40 \u0c21\u0c4d\u0c30\u0c3e\u0c17\u0c28\u0c4d.",
    ):
        local = engine.interpret(text)
        final = reconcile(
            GeminiInterpretation(intent="OTHER", user_affect="UNKNOWN", assistant_stance="PLAYFUL", reaction_candidate="NONE", confidence=0.9),
            local,
        )
        decision = EmotionalController().decide(final, local, text)
        assert local.intent == "TEASE", f"expected TEASE for {text!r}, got {local}"
        assert decision.reaction == "MOCK_ANNOYED", f"expected MOCK_ANNOYED for {text!r}, got {decision}"
