import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))

from assistant.understanding.engine import ConversationTurn, InputUnderstandingEngine


ENGINE = InputUnderstandingEngine()


def test_basic_intents():
    assert ENGINE.interpret("Explain Python decorators.").intent == "REQUEST_EXPLANATION"
    assert ENGINE.interpret("Open YouTube.").intent == "REQUEST_ACTION"
    assert ENGINE.interpret("I need help.").intent == "REQUEST_HELP"
    assert ENGINE.interpret("I want to tell you something.").intent == "SHARE_EXPERIENCE"


def test_affect_and_intensity():
    assert ENGINE.interpret("I am really happy today.").user_affect.primary == "HAPPY"
    assert ENGINE.interpret("I am frustrated with this bug.").user_affect.primary == "FRUSTRATED"
    assert ENGINE.interpret("I am feeling anxious.").user_affect.primary == "ANXIOUS"
    assert ENGINE.interpret("I am disappointed.").user_affect.primary == "DISAPPOINTED"
    assert ENGINE.interpret("Finally, I fixed it!").user_affect.primary == "RELIEVED"
    assert ENGINE.interpret("I've been trying for hours and nothing is working.").user_affect.primary == "FRUSTRATED"
    assert ENGINE.interpret("Bro you're getting dumber every day 😂").intent == "TEASE"


def test_negation_and_contrast():
    assert ENGINE.interpret("I am not happy.").user_affect.primary != "HAPPY"
    assert ENGINE.interpret("I am not angry.").user_affect.primary != "ANGRY"
    assert ENGINE.interpret("Great, another error!").signals.sarcasm
    result = ENGINE.interpret("I thought it would work, but it failed.")
    assert result.user_affect.primary in {"FRUSTRATED", "DISAPPOINTED"}


def test_humour_and_teasing():
    result = ENGINE.interpret("You are getting dumber every day 😂")
    assert result.intent == "TEASE"
    assert result.signals.humour and result.signals.playful_teasing
    assert ENGINE.interpret("Haha, that was funny.").intent == "JOKE"
    assert ENGINE.interpret("You are useless, bro 😂").signals.humour


def test_context_dependent_interpretation():
    prior = [ConversationTurn("user", "I have been fixing this issue all day.")]
    result = ENGINE.interpret("Finally, it works!", prior)
    assert result.context_used
    assert result.user_affect.primary in {"RELIEVED", "HAPPY"}
    assert "context:completed-prior-problem" in result.evidence

    prior = [ConversationTurn("user", "I am having a terrible day.")]
    result = ENGINE.interpret("Whatever, it doesn't matter.", prior)
    assert result.context_used
    assert result.user_affect.primary in {"SAD", "DISAPPOINTED"}


def test_ambiguity_and_mixed_emotions():
    assert ENGINE.interpret("Okay.").ambiguity == "HIGH"
    assert ENGINE.interpret("Hmm.").user_affect.primary == "UNKNOWN"
    result = ENGINE.interpret("I am excited but nervous.")
    assert result.user_affect.primary in {"EXCITED", "ANXIOUS"}
    assert result.user_affect.secondary in {"EXCITED", "ANXIOUS"}


def test_invalid_input_and_bounded_context():
    assert ENGINE.interpret(None).intent == "UNKNOWN"
    result = ENGINE.interpret("hello", [{"role": "user", "text": "x"}] * 100)
    assert result.context_used


def test_romanized_telugu_and_hindi_signals():
    telugu = ENGINE.interpret("Haa bro, funny ga matladutunnav!")
    assert telugu.language == "te"
    assert telugu.signals.humour
    assert telugu.intent in {"JOKE", "TEASE"}

    telugu_angry = ENGINE.interpret("Naku chala kopam vastundhi.")
    assert telugu_angry.language == "te"
    assert telugu_angry.user_affect.primary == "ANGRY"

    hindi = ENGINE.interpret("Yaar, kya funny joke hai!")
    assert hindi.language == "hi"
    assert hindi.signals.humour

    hindi_angry = ENGINE.interpret("Mujhe bahut gussa aa raha hai.")
    assert hindi_angry.language == "hi"
    assert hindi_angry.user_affect.primary == "ANGRY"


def test_multilingual_topic_and_distress_are_not_playful_reactions():
    assert ENGINE.interpret("Kopam ante enti?").intent in {"REQUEST_EXPLANATION", "ASK_INFORMATION"}
    assert ENGINE.interpret("Maa friend ki kopam vachindhi.").user_affect.primary == "ANGRY"
    assert ENGINE.interpret("Main bahut pareshan hoon.").user_affect.primary == "ANGRY"

