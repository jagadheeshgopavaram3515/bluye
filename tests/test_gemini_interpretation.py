import sys
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))

from assistant.llm.interpretation import parse_response, reconcile
from assistant.llm.gemini import GeminiClient
from assistant.understanding.engine import InputUnderstandingEngine


def test_valid_structured_response_and_plain_reply():
    result = parse_response('[[BLUYE_REPLY]]That is great news![[/BLUYE_REPLY]]'
                            '[[BLUYE_META]]{"intent":"CASUAL_CHAT","user_affect":"HAPPY",'
                            '"assistant_stance":"ENTHUSIASTIC","response_tone":"ENTHUSIASTIC",'
                            '"reaction_candidate":"NONE","confidence":0.8}[[/BLUYE_META]]')
    assert result.reply == "That is great news!"
    assert result.interpretation.source == "GEMINI"
    assert result.interpretation.confidence == 0.8


def test_malformed_or_missing_metadata_falls_back_to_stage1():
    local = InputUnderstandingEngine().interpret("Haha, that was funny.")
    for raw in ("Hello there", "[[BLUYE_REPLY]]Hello[[/BLUYE_REPLY]][[BLUYE_META]]bad"):
        result = parse_response(raw, local)
        assert result.reply.startswith("Hello")
        assert result.interpretation.source == "STAGE1_FALLBACK"


def test_invalid_values_are_safe_and_metadata_never_leaks():
    result = parse_response('[[BLUYE_REPLY]]ನಮಸ್ಕಾರ[[/BLUYE_REPLY]]'
                            '[[BLUYE_META]]{"intent":"invalid","user_affect":"???",'
                            '"confidence":"bad"}[[/BLUYE_META]]')
    assert result.reply == "ನಮಸ್ಕಾರ"
    assert result.interpretation.intent == "OTHER"
    assert result.interpretation.user_affect == "UNKNOWN"
    assert "BLUYE_META" not in result.reply


def test_empty_response_is_safe():
    result = parse_response("", None)
    assert result.reply == ""
    assert result.interpretation.source == "SAFE_FALLBACK"


def test_protocol_envelope_never_leaks_into_spoken_reply():
    raw = ('[[BLUYE_REPLY]]Namaste, ela unnaru?[[/BLUYE_REPLY]] '
           '[[BLUYE_META]]{"intent":"CASUAL_CHAT","confidence":0.8}[[/BLUYE_META]]')
    result = parse_response(raw)
    assert result.reply == "Namaste, ela unnaru?"
    assert "BLUYE_META" not in result.reply
    assert "BLUYE_REPLY" not in result.reply


def test_stage2_uses_one_generation_request_and_keeps_reply_plain():
    client = GeminiClient.__new__(GeminiClient)
    client.model = "test-model"
    client._build_prompt = Mock(return_value="base prompt")
    client._remember_current_speaker = Mock()
    client.realtime = Mock()
    client.realtime.needs_realtime.return_value = False
    client._client = Mock()
    client._client.models.generate_content_stream.return_value = [
        Mock(text='[[BLUYE_REPLY]]Explain it simply.[[/BLUYE_REPLY]]'
                   '[[BLUYE_META]]{"intent":"EXPLANATION","user_affect":"CURIOUS",'
                   '"assistant_stance":"CURIOUS","response_tone":"NATURAL",'
                    '"reaction_candidate":"NONE","confidence":0.9}[[/BLUYE_META]]')
    ]
    result = client.stream_with_interpretation("How does it work?", None)
    assert result.reply == "Explain it simply."
    assert result.interpretation.intent == "EXPLANATION"
    assert client._client.models.generate_content_stream.call_count == 1
    client._remember_current_speaker.assert_called_once_with("How does it work?", "Explain it simply.")


def test_reply_thinking_level_only_sent_to_gemini_3_models():
    with patch("assistant.llm.gemini.config.GEMINI_CHAT_THINKING_LEVEL", "minimal"), \
         patch("assistant.llm.gemini.config.GEMINI_CHAT_TIMEOUT_MS", 12000):
        assert GeminiClient._chat_kwargs("gemini-3.5-flash-lite") == {"config": {
            "http_options": {"timeout": 12000}, "thinking_config": {"thinking_level": "minimal"}}}
        assert GeminiClient._chat_kwargs("gemini-2.5-flash") == {"config": {"http_options": {"timeout": 12000}}}
    with patch("assistant.llm.gemini.config.GEMINI_CHAT_THINKING_LEVEL", ""), \
         patch("assistant.llm.gemini.config.GEMINI_CHAT_TIMEOUT_MS", 0):
        assert GeminiClient._chat_kwargs("gemini-3.5-flash-lite") == {}


def test_unknown_gemini_affect_uses_meaningful_local_affect():
    local = InputUnderstandingEngine().interpret("I've been trying for hours and it is still not working.")
    result = reconcile(parse_response('[[BLUYE_REPLY]]Let us fix it.[[/BLUYE_REPLY]]'
                                      '[[BLUYE_META]]{"intent":"OTHER","user_affect":"UNKNOWN",'
                                      '"assistant_stance":"NEUTRAL","response_tone":"NATURAL",'
                                      '"reaction_candidate":"NONE","confidence":0.95}[[/BLUYE_META]]', local).interpretation, local)
    assert result.intent == "VENTING"
    assert result.user_affect == "FRUSTRATED"
    assert result.assistant_stance == "CALM"
    assert result.source == "GEMINI_RECONCILED"


def test_other_intent_uses_local_intent_but_preserves_meaningful_stance():
    local = InputUnderstandingEngine().interpret("I failed my interview today.")
    result = reconcile(parse_response('[[BLUYE_REPLY]]That hurts.[[/BLUYE_REPLY]]'
                                      '[[BLUYE_META]]{"intent":"OTHER","user_affect":"UNKNOWN",'
                                      '"assistant_stance":"SUPPORTIVE","response_tone":"NATURAL",'
                                      '"reaction_candidate":"NONE","confidence":0.95}[[/BLUYE_META]]', local).interpretation, local)
    assert result.intent == "VENTING"
    assert result.user_affect in {"FRUSTRATED", "DISAPPOINTED"}
    assert result.assistant_stance == "SUPPORTIVE"


def test_neutral_gemini_metadata_for_playful_input_is_reconciled():
    local = InputUnderstandingEngine().interpret("Bro, you are getting dumber every day 😂")
    result = reconcile(parse_response('[[BLUYE_REPLY]]Give me another chance.[[/BLUYE_REPLY]]'
                                      '[[BLUYE_META]]{"intent":"OTHER","user_affect":"UNKNOWN",'
                                      '"assistant_stance":"NEUTRAL","response_tone":"NATURAL",'
                                      '"reaction_candidate":"NONE","confidence":0.9}[[/BLUYE_META]]', local).interpretation, local)
    assert result.intent == "TEASING"
    assert result.user_affect in {"HUMOUR", "PLAYFUL"}
    assert result.assistant_stance == "PLAYFUL"


def test_low_confidence_local_does_not_override_strong_gemini():
    local = InputUnderstandingEngine().interpret("Interesting")
    result = reconcile(parse_response('[[BLUYE_REPLY]]Tell me more.[[/BLUYE_REPLY]]'
                                      '[[BLUYE_META]]{"intent":"CASUAL_CHAT","user_affect":"CURIOUS",'
                                      '"assistant_stance":"CURIOUS","response_tone":"NATURAL",'
                                      '"reaction_candidate":"NONE","confidence":0.9}[[/BLUYE_META]]', local).interpretation, local)
    assert result.intent == "CASUAL_CHAT"
    assert result.user_affect == "CURIOUS"
    assert result.assistant_stance == "CURIOUS"


def test_both_uncertain_remain_safe_neutral():
    result = parse_response('[[BLUYE_REPLY]]Okay.[[/BLUYE_REPLY]]'
                            '[[BLUYE_META]]{"intent":"OTHER","user_affect":"UNKNOWN",'
                            '"assistant_stance":"NEUTRAL","response_tone":"NATURAL",'
                            '"reaction_candidate":"NONE","confidence":0.2}[[/BLUYE_META]]',
                            InputUnderstandingEngine().interpret("Okay."))
    assert result.interpretation.intent == "OTHER"
    assert result.interpretation.user_affect == "UNKNOWN"
    assert result.interpretation.assistant_stance == "NEUTRAL"


def test_strong_romanized_humour_rescues_gemini_none():
    local = InputUnderstandingEngine().interpret("Rey, navvu aagadam ledhu ra!")
    raw = ('[[BLUYE_REPLY]]That sounds fun.[[/BLUYE_REPLY]]'
           '[[BLUYE_META]]{"intent":"CASUAL_CHAT","user_affect":"NEUTRAL",'
           '"assistant_stance":"NEUTRAL","reaction_candidate":"NONE",'
           '"confidence":0.9}[[/BLUYE_META]]')
    result = parse_response(raw, local)
    assert result.interpretation.reaction_candidate == "LAUGH"
    assert result.interpretation.source == "GEMINI_RECONCILED"


def test_multilingual_distress_cannot_be_promoted_to_laugh():
    local = InputUnderstandingEngine().interpret("Mujhe bahut gussa aa raha hai.")
    raw = ('[[BLUYE_REPLY]]I understand.[[/BLUYE_REPLY]]'
           '[[BLUYE_META]]{"intent":"VENTING","user_affect":"ANGRY",'
           '"assistant_stance":"SUPPORTIVE","reaction_candidate":"NONE",'
           '"confidence":0.9}[[/BLUYE_META]]')
    result = parse_response(raw, local)
    assert result.interpretation.reaction_candidate == "NONE"


def test_reconcile_preserves_valid_hungry_candidate_and_blocks_distress_reaction():
    hungry_local = InputUnderstandingEngine().interpret("\u0c06 \u0c15\u0c32\u0c47\u0c38\u0c4d\u0c24\u0c41\u0c28\u0c4d\u0c28\u0c3e\u0c35\u0c4d \u0c32\u0c4b\u0c2f\u0c47 \u0c28\u0c40\u0c15\u0c41?")
    hungry = parse_response(
        '[[BLUYE_REPLY]]\u0c28\u0c3e\u0c15\u0c41 \u0c06\u0c15\u0c32\u0c3f \u0c35\u0c47\u0c38\u0c4d\u0c24\u0c4b\u0c02\u0c26\u0c3f![[/BLUYE_REPLY]]'
        '[[BLUYE_META]]{"intent":"CASUAL_CHAT","user_affect":"UNKNOWN",'
        '"assistant_stance":"PLAYFUL","reaction_candidate":"HUNGRY","confidence":0.9}[[/BLUYE_META]]',
        hungry_local,
    )
    assert hungry.interpretation.reaction_candidate == "HUNGRY"

    distress_local = InputUnderstandingEngine().interpret("\u0c28\u0c3e\u0c15\u0c41 \u0c1a\u0c3e\u0c32\u0c3e \u0c2c\u0c3e\u0c27\u0c17\u0c3e \u0c09\u0c02\u0c26\u0c3f.")
    distress = parse_response(
        '[[BLUYE_REPLY]]I am here.[[/BLUYE_REPLY]]'
        '[[BLUYE_META]]{"intent":"CASUAL_CHAT","user_affect":"SAD",'
        '"assistant_stance":"SUPPORTIVE","reaction_candidate":"LAUGH","confidence":0.9}[[/BLUYE_META]]',
        distress_local,
    )
    assert distress.interpretation.reaction_candidate == "NONE"
