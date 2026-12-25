"""Validated Stage 2 interpretation metadata and response-envelope parsing."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import logging
import re
from typing import Any

from assistant.understanding.engine import InputInterpretation


_reaction_log = logging.getLogger("reaction_diag")

INTENTS = frozenset({"INFORMATION", "EXPLANATION", "HELP", "CASUAL_CHAT", "HUMOUR", "TEASING", "VENTING", "REASSURANCE", "ACTION", "OTHER"})
AFFECTS = frozenset({"HAPPY", "SAD", "ANGRY", "FRUSTRATED", "ANXIOUS", "EXCITED", "DISAPPOINTED", "RELIEVED", "CURIOUS", "CONFUSED", "PROUD", "HUMOUR", "PLAYFUL", "NEUTRAL", "UNKNOWN"})
STANCES = frozenset({"SUPPORTIVE", "PLAYFUL", "CURIOUS", "CALM", "ENTHUSIASTIC", "SYMPATHETIC", "NEUTRAL"})
TONES = frozenset({"NATURAL", "WARM", "PLAYFUL", "REASSURING", "SERIOUS", "ENTHUSIASTIC", "CALM"})
REACTIONS = frozenset({"NONE", "LAUGH", "PLAYFUL", "MOCK_ANNOYED", "HUNGRY"})

# Stage 1 confidence is heuristic, not calibrated probability.  This threshold
# is deliberately modest: it lets clear local cues rescue Gemini's generic
# OTHER/UNKNOWN output while leaving genuinely ambiguous turns neutral.
LOCAL_MEANINGFUL_THRESHOLD = 0.44
# Local reaction rescue is narrower than general interpretation.  0.55 is the
# engine's MEDIUM-confidence boundary; it admits multi-marker transliterated
# phrases without making isolated words reaction triggers.
LOCAL_REACTION_THRESHOLD = 0.55

_META_RE = re.compile(r"\[\[BLUYE_META\]\](.*?)\[\[/BLUYE_META\]\]", re.I | re.S)
_REPLY_RE = re.compile(r"\[\[BLUYE_REPLY\]\](.*?)\[\[/BLUYE_REPLY\]\]", re.I | re.S)


def _enum(value: Any, allowed: frozenset[str], default: str) -> str:
    value = str(value or "").strip().upper()
    return value if value in allowed else default


def _confidence(value: Any, default: float) -> float:
    try:
        value = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(1.0, value))


@dataclass(frozen=True)
class GeminiInterpretation:
    intent: str = "OTHER"
    user_affect: str = "UNKNOWN"
    assistant_stance: str = "NEUTRAL"
    response_tone: str = "NATURAL"
    reaction_candidate: str = "NONE"
    reaction_reason: str = ""
    confidence: float = 0.0
    source: str = "SAFE_FALLBACK"

    def __post_init__(self) -> None:
        if self.intent not in INTENTS:
            raise ValueError(self.intent)
        if self.user_affect not in AFFECTS:
            raise ValueError(self.user_affect)
        if self.assistant_stance not in STANCES:
            raise ValueError(self.assistant_stance)
        if self.response_tone not in TONES:
            raise ValueError(self.response_tone)
        if self.reaction_candidate not in REACTIONS:
            raise ValueError(self.reaction_candidate)
        object.__setattr__(self, "confidence", _confidence(self.confidence, 0.0))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class StructuredGeneration:
    reply: str
    interpretation: GeminiInterpretation
    original_reply: str = ""
    guard_intervened: bool = False
    guard_reasons: tuple[str, ...] = ()


def fallback_from_local(local: InputInterpretation | None) -> GeminiInterpretation:
    if local is None:
        return GeminiInterpretation()
    intent_map = {
        "ASK_INFORMATION": "INFORMATION", "REQUEST_EXPLANATION": "EXPLANATION",
        "REQUEST_HELP": "HELP", "SHARE_NEWS": "CASUAL_CHAT",
        "SHARE_EXPERIENCE": "CASUAL_CHAT", "VENT": "VENTING", "JOKE": "HUMOUR",
        "TEASE": "TEASING", "REQUEST_ACTION": "ACTION", "GREETING": "CASUAL_CHAT",
        "EXPRESS_DISSATISFACTION": "VENTING", "SEEK_REASSURANCE": "REASSURANCE",
    }
    affect = local.user_affect.primary
    stance = "NEUTRAL"
    tone = "NATURAL"
    if affect in {"SAD", "ANXIOUS", "DISAPPOINTED"}:
        stance, tone = "SUPPORTIVE", "REASSURING"
    elif affect in {"FRUSTRATED", "ANGRY"}:
        stance, tone = "CALM", "CALM"
    elif affect in {"HAPPY", "EXCITED", "PROUD", "RELIEVED"}:
        stance, tone = "ENTHUSIASTIC", "ENTHUSIASTIC"
    elif affect in {"HUMOUR", "PLAYFUL"}:
        stance, tone = "PLAYFUL", "PLAYFUL"
    reaction = "NONE"
    if local.intent == "TEASE" and (local.signals.playful_teasing or local.signals.humour):
        reaction = "MOCK_ANNOYED"
    elif local.signals.humour and local.intent == "JOKE":
        reaction = "LAUGH"
    return GeminiInterpretation(
        intent=intent_map.get(local.intent, "OTHER"), user_affect=affect,
        assistant_stance=stance, response_tone=tone, reaction_candidate=reaction,
        reaction_reason="local humorous cue" if reaction != "NONE" else "",
        confidence=local.confidence, source="STAGE1_FALLBACK",
    )


def reconcile(gemini: GeminiInterpretation,
              local: InputInterpretation | None) -> GeminiInterpretation:
    """Reconcile syntactically valid Gemini metadata with local evidence.

    This is field-level, conservative reconciliation. It does not copy user
    affect into assistant stance; stance uses an independent response-policy
    mapping only when Gemini supplied no meaningful stance for a clear local cue.
    """
    gemini_distress = (
        gemini.user_affect in {"SAD", "ANGRY", "FRUSTRATED", "ANXIOUS", "DISAPPOINTED"}
        or gemini.assistant_stance in {"SUPPORTIVE", "SYMPATHETIC", "CALM"}
    )
    if gemini_distress and gemini.reaction_candidate != "NONE":
        gemini = GeminiInterpretation(
            intent=gemini.intent, user_affect=gemini.user_affect,
            assistant_stance=gemini.assistant_stance, response_tone=gemini.response_tone,
            reaction_candidate="NONE", reaction_reason="", confidence=gemini.confidence,
            source="GEMINI_RECONCILED",
        )
    if local is None or local.confidence < LOCAL_MEANINGFUL_THRESHOLD:
        return gemini

    local_fallback = fallback_from_local(local)
    intent = gemini.intent
    affect = gemini.user_affect
    stance = gemini.assistant_stance
    tone = gemini.response_tone
    changed = False

    if intent == "OTHER" and local_fallback.intent != "OTHER":
        intent = local_fallback.intent
        changed = True
    elif local_fallback.intent == "TEASING" and intent not in {"TEASING", "HUMOUR"}:
        # A clear direct tease is not an information request, even if Gemini
        # overweights an interrogative-looking phrase in the surrounding text.
        intent = "TEASING"
        changed = True
    if affect == "UNKNOWN" and local.user_affect.primary != "UNKNOWN":
        affect = local.user_affect.primary
        changed = True

    # A neutral stance is meaningful for ordinary turns, but not when local
    # evidence clearly indicates distress or playful teasing.
    if stance == "NEUTRAL":
        if local.user_affect.primary in {"SAD", "ANXIOUS", "DISAPPOINTED"}:
            stance, tone = "SUPPORTIVE", "REASSURING"
            changed = True
        elif local.user_affect.primary in {"FRUSTRATED", "ANGRY"}:
            stance, tone = "CALM", "CALM"
            changed = True
        elif local.user_affect.primary in {"HUMOUR", "PLAYFUL"} or local.intent in {"JOKE", "TEASE"}:
            stance, tone = "PLAYFUL", "PLAYFUL"
            changed = True
        elif local.user_affect.primary in {"HAPPY", "EXCITED", "PROUD", "RELIEVED"}:
            stance, tone = "ENTHUSIASTIC", "ENTHUSIASTIC"
            changed = True

    # Never let a reaction survive when local evidence contradicts it. A strong
    # local JOKE/TEASE signal may rescue Gemini's NONE because Romanized Telugu
    # and Hindi are not always understood by the model. This is deliberately
    # narrower than general reconciliation: explanatory/action requests,
    # distress, and a clear supportive stance cannot be promoted.
    reaction = gemini.reaction_candidate
    reason = gemini.reaction_reason
    rescue_attempted = reaction == "NONE" and local.intent in {"JOKE", "TEASE"}
    rescue_reason = "not_applicable"
    distress = (
        local.user_affect.primary in {"SAD", "ANGRY", "FRUSTRATED", "ANXIOUS", "DISAPPOINTED"}
        or affect in {"SAD", "ANGRY", "FRUSTRATED", "ANXIOUS", "DISAPPOINTED"}
        or stance in {"SUPPORTIVE", "SYMPATHETIC", "CALM"}
    )
    if reaction != "NONE" and distress:
        reaction = "NONE"
        changed = True
        rescue_reason = "discarded_due_to_distress"
    elif reaction in {"LAUGH", "MOCK_ANNOYED"} and not (local.signals.humour or local.signals.playful_teasing):
        if intent in {"INFORMATION", "EXPLANATION", "HELP", "ACTION", "VENTING"}:
            reaction = "NONE"
            changed = True
            rescue_reason = "discarded_incompatible_gemini_reaction"
    elif (
        reaction == "NONE"
        and local.confidence >= LOCAL_REACTION_THRESHOLD
        and local.intent in {"JOKE", "TEASE"}
        and (local.signals.humour or local.signals.playful_teasing)
        and local.user_affect.primary not in {"SAD", "ANGRY", "FRUSTRATED", "ANXIOUS", "DISAPPOINTED"}
        and stance not in {"SUPPORTIVE", "SYMPATHETIC", "CALM"}
        and intent not in {"INFORMATION", "EXPLANATION", "HELP", "ACTION"}
    ):
        reaction = "MOCK_ANNOYED" if intent == "TEASING" else "LAUGH"
        changed = True
        reason = "strong local multilingual humour cue"
        rescue_reason = "passed"
    else:
        if rescue_attempted and rescue_reason == "not_applicable":
            rescue_reason = "failed_threshold_or_conflict"

    _reaction_log.warning(
        "[REACTION_DIAG] reconcile local=%s gemini=%s result=%s rescue_attempted=%s rescue_reason=%s",
        {
            "intent": local.intent, "affect": local.user_affect.primary,
            "language": local.language, "humour": local.signals.humour,
            "playful": local.signals.playful_teasing, "confidence": local.confidence,
        },
        {
            "intent": gemini.intent, "affect": gemini.user_affect,
            "stance": gemini.assistant_stance, "reaction": gemini.reaction_candidate,
            "confidence": gemini.confidence,
        },
        {"intent": intent, "affect": affect, "stance": stance, "reaction": reaction},
        rescue_attempted, rescue_reason,
    )

    return GeminiInterpretation(
        intent=intent, user_affect=affect, assistant_stance=stance,
        response_tone=tone, reaction_candidate=reaction,
        reaction_reason=reason if changed and reaction != gemini.reaction_candidate else gemini.reaction_reason,
        confidence=max(gemini.confidence, local.confidence) if changed else gemini.confidence,
        source="GEMINI_RECONCILED" if changed else gemini.source,
    )


def parse_response(raw: str | None, local: InputInterpretation | None = None) -> StructuredGeneration:
    """Extract the spoken reply and validate optional Gemini metadata."""
    raw = (raw or "").strip()
    reply_match = _REPLY_RE.search(raw)
    reply = (reply_match.group(1) if reply_match else raw).strip()
    # Final safety net for partial/malformed envelopes. Protocol markers and
    # metadata must never become spoken text or reach the UI.
    if not reply_match:
        reply = re.sub(r"\[\[/?BLUYE_REPLY\]\]", "", reply, flags=re.I)
        reply = re.sub(r"\[\[BLUYE_META\]\].*?(?:\[\[/BLUYE_META\]\]|$)", "", reply, flags=re.I | re.S).strip()
    if not reply:
        return StructuredGeneration("", fallback_from_local(local))
    meta_match = _META_RE.search(raw)
    if not meta_match:
        return StructuredGeneration(reply, fallback_from_local(local))
    try:
        data = json.loads(meta_match.group(1).strip())
        if not isinstance(data, dict):
            raise ValueError("metadata is not an object")
        gemini = GeminiInterpretation(
            intent=_enum(data.get("intent"), INTENTS, "OTHER"),
            user_affect=_enum(data.get("user_affect"), AFFECTS, "UNKNOWN"),
            assistant_stance=_enum(data.get("assistant_stance"), STANCES, "NEUTRAL"),
            response_tone=_enum(data.get("response_tone"), TONES, "NATURAL"),
            reaction_candidate=_enum(data.get("reaction_candidate"), REACTIONS, "NONE"),
            reaction_reason=str(data.get("reaction_reason") or "")[:160],
            confidence=_confidence(data.get("confidence"), 0.0),
            source="GEMINI",
        )
        return StructuredGeneration(reply, reconcile(gemini, local))
    except (ValueError, TypeError, json.JSONDecodeError):
        return StructuredGeneration(reply, fallback_from_local(local))


__all__ = ["GeminiInterpretation", "StructuredGeneration", "LOCAL_MEANINGFUL_THRESHOLD", "LOCAL_REACTION_THRESHOLD", "fallback_from_local", "parse_response", "reconcile"]
