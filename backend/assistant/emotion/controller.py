"""Deterministic Stage 3 emotional behaviour controller.

This module selects an expressive stance and an optional reaction.  It does
not call Gemini, perform I/O, or play media.  Reaction selection is deliberately
conservative; ``NONE`` is a normal and common result.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Any

from assistant.llm.interpretation import GeminiInterpretation
from assistant.understanding.engine import InputInterpretation

_DIRECT_HUNGER_PHRASES = (
    # English
    "are you hungry", "do you feel hungry", "feeling hungry",
    "do you want food", "want some food", "shall we eat",
    "should we eat", "ready to eat",
    # Telugish
    "neeku aakali", "aakali ga undha", "aakali ga unda", "aakaliga undha",
    "aakaliga unda", "neeku aakali undha", "neeku aakali unda",
    "aakalesthundha", "aakalesthunda", "aakalestundha", "aakalestunda",
    "aakali vesthundha", "aakali vesthunda", "aakali vestundha", "aakali vestunda",
    "aakali undha", "aakali unda",
    # Hinglish
    "kya tumhe bhookh lagi", "tumhe bhookh lagi", "tujhe bhookh lagi",
    "aapko bhookh lagi", "bhookh lagi hai kya", "bhookh lagi kya",
    "bhook lagi kya", "bhookh lag rahi hai kya", "khana khaoge",
    "khana khaogi", "kuch khaoge", "kuch khaogi",
    # Telugu script
    "\u0c28\u0c40\u0c15\u0c41 \u0c06\u0c15\u0c32\u0c3f",                         # నీకు ఆకలి
    "\u0c06\u0c15\u0c32\u0c3f \u0c17\u0c3e \u0c09\u0c02\u0c26\u0c3e",             # ఆకలి గా ఉందా
    "\u0c06\u0c15\u0c32\u0c3f \u0c17\u0c3e \u0c09\u0c02\u0c26",                 # ఆకలి గా ఉంద
    "\u0c06\u0c15\u0c32\u0c3f\u0c17\u0c3e \u0c09\u0c02\u0c26\u0c3e",             # ఆకలిగా ఉందా
    "\u0c06\u0c15\u0c32\u0c3f\u0c17\u0c3e \u0c09\u0c02\u0c26",                 # ఆకలిగా ఉంద
    "\u0c06\u0c15\u0c32\u0c3f \u0c09\u0c02\u0c26\u0c3e",                         # ఆకలి ఉందా
    "\u0c06\u0c15\u0c32\u0c47\u0c38\u0c4d\u0c24\u0c41\u0c02\u0c26\u0c3e",         # ఆకలేస్తుందా
    "\u0c06\u0c15\u0c32\u0c47\u0c38\u0c4d\u0c24\u0c4b\u0c02\u0c26\u0c3e",         # ఆకలేస్తోందా
    "\u0c06\u0c15\u0c32\u0c47\u0c38\u0c4d\u0c24\u0c41\u0c28\u0c4d\u0c28\u0c26\u0c3e", # ఆకలేస్తున్నదా
    "\u0c06\u0c15\u0c32\u0c3f \u0c35\u0c47\u0c38\u0c4d\u0c24\u0c41\u0c02\u0c26\u0c3e", # ఆకలి వేస్తుందా
    "\u0c06\u0c15\u0c32\u0c3f \u0c35\u0c47\u0c38\u0c4d\u0c24\u0c4b\u0c02\u0c26\u0c3e", # ఆకలి వేస్తోందా
    "\u0c24\u0c3f\u0c02\u0c1f\u0c3e\u0c35\u0c3e",                                 # తింటావా
    "\u0c24\u0c3f\u0c02\u0c26\u0c3e\u0c2e\u0c3e",                                 # తిందామా
    # Hindi Devanagari script
    "\u0915\u094d\u092f\u093e \u0924\u0941\u092e\u094d\u0939\u0947\u0902 \u092d\u0942\u0916", # क्या तुम्हें भूख
    "\u0924\u0941\u092e\u094d\u0939\u0947\u0902 \u092d\u0942\u0916",             # तुम्हें भूख
    "\u0924\u0941\u091d\u0947 \u092d\u0942\u0916",                                 # तुझे भूख
    "\u0906\u092a\u0915\u094b \u092d\u0942\u0916",                                 # आपको भूख
    "\u092d\u0942\u0916 \u0932\u0917\u0940 \u0939\u0948 \u0915\u094d\u092f\u093e", # भूख लगी है क्या
    "\u092d\u0942\u0916 \u0932\u0917\u0940 \u0915\u094d\u092f\u093e",             # भूख लगी क्या
    "\u092d\u0942\u0916 \u0932\u0917 \u0930\u0939\u0940 \u0939\u0948 \u0915\u094d\u092f\u093e", # भूख लग रही है क्या
    "\u0916\u093e\u0928\u093e \u0916\u093e\u0913\u0917\u0947",                     # खाना खाओगे
    "\u0916\u093e\u0928\u093e \u0916\u093e\u0913\u0917\u0940",                     # खाना खाओगी
    "\u0915\u0941\u091b \u0916\u093e\u0913\u0917\u0947",                         # कुछ खाओगे
    "\u0915\u0941\u091b \u0916\u093e\u0913\u0917\u0940",                         # कुछ खाओगी
)
_DIRECT_HUNGER_RE = re.compile(
    r"(?:\b(?:tumhe|tujhe|aapko|kya)\b.{0,14}\bbhoo?kh\b)"
    r"|(?:(?:\u0924\u0941\u092e\u094d\u0939\u0947\u0902|\u0924\u0941\u091d\u0947|\u0906\u092a\u0915\u094b|\u0915\u094d\u092f\u093e).{0,16}\u092d\u0942\u0916)"
    r"|(?:\u092d\u0942\u0916.{0,18}(?:\u0932\u0917\u0940|\u0932\u0917 \u0930\u0939\u0940).{0,6}\?)"
    r"|(?:\u0c06\s*\u0c15\u0c32[\u0c3f\u0c40\u0c46\u0c47]\s*(?:\u0c35\u0c47)?(?:\u0c38\u0c4d\u0c24\u0c41\u0c02\u0c26\u0c3e|\u0c38\u0c4d\u0c24\u0c4b\u0c02\u0c26\u0c3e|\u0c38\u0c4d\u0c24\u0c41\u0c28\u0c4d\u0c28\u0c26\u0c3e|\u0c38\u0c4d\u0c24\u0c41\u0c28\u0c4d\u0c28\u0c3e\u0c35\u0c3e|\u0c17\u0c3e\s*\u0c09\u0c02\u0c26\u0c3e?|\u0c09\u0c02\u0c26\u0c3e))"
    r"|(?:(?:\u0c28\u0c40\u0c15\u0c41|\u0c2c\u0c4d\u0c32\u0c42[\u0c2f\u0c3f]*).{0,24}\u0c06\s*\u0c15\u0c32[\u0c3f\u0c40\u0c46\u0c47]|\u0c06\s*\u0c15\u0c32[\u0c3f\u0c40\u0c46\u0c47].{0,24}\u0c28\u0c40\u0c15\u0c41)"
    r"|\ba?akali\s*(?:ga\s*)?(?:undha|unda|vesthundha|vesthunda|vestundha|vestunda|esthundha|esthunda|estundha|estunda|lesthundha|lesthunda|lestundha|lestunda)\b"
    r"|(?:\b(?:neeku|niku)\b.{0,18}\ba?akali\b|\ba?akali\b.{0,18}\b(?:neeku|niku)\b)"
)
_FOOD_TERMS = (
    "biryani", "pizza", "food", "lunch", "dinner", "eating", "tiffin", "khana", "roti", "samosa",
    "\u0c2c\u0c3f\u0c30\u0c4d\u0c2f\u0c3e\u0c28\u0c40", "\u0c2a\u0c3f\u0c1c\u0c4d\u0c1c\u0c3e",
    "\u0c2d\u0c4b\u0c1c\u0c28\u0c02", "\u0c24\u0c3f\u0c02\u0c21\u0c3f", "\u0c1f\u0c3f\u0c2b\u0c3f\u0c28\u0c4d",
    "\u092c\u093f\u0930\u092f\u093e\u0928\u0940", "\u092a\u093f\u091c\u093c\u094d\u091c\u093e",
    "\u092a\u093f\u091c\u094d\u091c\u093e", "\u0916\u093e\u0928\u093e", "\u0930\u094b\u091f\u0940", "\u0938\u092e\u094b\u0938\u093e",
)
_OFFER_TERMS = (
    "do you want some", "want some", "have some", "share",
    "join me", "wish you could", "for you",
    "kavala", "tintava", "thintava", "chahiye", "chaahiye", "khaoge", "khaogi",
    "\u0c15\u0c3e\u0c35\u0c3e\u0c32\u0c3e", "\u0c24\u0c3f\u0c02\u0c1f\u0c3e\u0c35\u0c3e", "\u0c24\u0c3f\u0c28\u0c35\u0c3e",
    "\u091a\u093e\u0939\u093f\u090f", "\u0916\u093e\u0913\u0917\u0947", "\u0916\u093e\u0913\u0917\u0940",
)


def _matches_hunger_question(text: str) -> bool:
    return (
        any(phrase in text for phrase in _DIRECT_HUNGER_PHRASES)
        or bool(_DIRECT_HUNGER_RE.search(text))
        or ("hungry" in text and "you" in text and "?" in text)
    )

EMOTIONS = frozenset({"NEUTRAL", "HAPPY", "EXCITED", "PLAYFUL", "CURIOUS", "SAD", "FRUSTRATED", "ANGRY", "SUPPORTIVE", "SYMPATHETIC", "MOCK_ANNOYED", "HUNGRY"})
REACTIONS = frozenset({"NONE", "LAUGH", "PLAYFUL", "MOCK_ANNOYED", "HUNGRY"})
VOICE_STYLES = frozenset({"NATURAL", "WARM", "PLAYFUL", "ENTHUSIASTIC", "CALM", "SOFT", "CURIOUS"})
AVATAR_STATES = frozenset({"IDLE", "LISTENING", "THINKING", "SPEAKING", "PLAYFUL", "EMPATHETIC"})
DURATIONS = frozenset({"NONE", "SHORT", "MEDIUM"})


@dataclass(frozen=True)
class EmotionalDecision:
    emotion: str = "NEUTRAL"
    intensity: int = 0
    reaction: str = "NONE"
    reaction_reason: str = "No deliberate reaction warranted."
    voice_style: str = "NATURAL"
    avatar_state: str = "SPEAKING"
    duration_hint: str = "NONE"
    confidence: float = 0.0
    decision_source: str = "LOCAL_CONTROLLER"

    def __post_init__(self) -> None:
        if self.emotion not in EMOTIONS:
            raise ValueError(self.emotion)
        if self.reaction not in REACTIONS:
            raise ValueError(self.reaction)
        if self.voice_style not in VOICE_STYLES:
            raise ValueError(self.voice_style)
        if self.avatar_state not in AVATAR_STATES:
            raise ValueError(self.avatar_state)
        if self.duration_hint not in DURATIONS:
            raise ValueError(self.duration_hint)
        object.__setattr__(self, "intensity", max(0, min(3, int(self.intensity))))
        object.__setattr__(self, "confidence", max(0.0, min(1.0, float(self.confidence))))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class EmotionalController:
    """Fast, per-connection policy engine with bounded reaction memory."""

    MIN_CONFIDENCE = 0.55
    REACTION_CONFIDENCE = 0.68

    def __init__(self) -> None:
        self._last_reaction = "NONE"

    def decide(self, interpretation: GeminiInterpretation | None = None,
               local: InputInterpretation | None = None,
               user_text: str = "") -> EmotionalDecision:
        interp = interpretation if isinstance(interpretation, GeminiInterpretation) else GeminiInterpretation()
        confidence = max(float(interp.confidence), float(local.confidence) if local else 0.0)
        affect = interp.user_affect
        intent = interp.intent
        stance = interp.assistant_stance
        low = (user_text or "").lower()

        # Explicit food offers/questions are strong lexical evidence even when
        # Gemini is unavailable and the local classifier reports low confidence.
        # Keep this narrow so ordinary low-confidence conversation stays neutral.
        if self._explicit_hunger_context(low):
            reaction = "HUNGRY"
            return self._finish(
                "HUNGRY" if reaction != "NONE" else "PLAYFUL", 1, reaction,
                "Explicit hunger question or food offer addressed to Bluye.",
                "PLAYFUL", "PLAYFUL", "SHORT" if reaction != "NONE" else "NONE", confidence,
            )

        if confidence < self.MIN_CONFIDENCE:
            return self._finish("NEUTRAL", 0, "NONE", "Ambiguous or low-confidence interpretation.", "NATURAL", "SPEAKING", "NONE", confidence)

        if affect in {"SAD", "DISAPPOINTED"} or stance in {"SUPPORTIVE", "SYMPATHETIC"} and affect in {"SAD", "DISAPPOINTED", "UNKNOWN"}:
            return self._finish("SYMPATHETIC", 1, "NONE", "Genuine difficulty calls for quiet support.", "SOFT", "EMPATHETIC", "NONE", confidence)
        if affect in {"ANXIOUS", "FRUSTRATED", "ANGRY"} or (
            local is not None and local.user_affect.primary in {"SAD", "DISAPPOINTED", "ANXIOUS", "FRUSTRATED", "ANGRY"}
        ):
            return self._finish("SUPPORTIVE", 1, "NONE", "Distress should receive calm help, not a reaction.", "CALM", "EMPATHETIC", "NONE", confidence)

        if self._direct_hunger_question(low, confidence) or self._food_playfulness(low, affect, intent, confidence):
            reaction = "HUNGRY"
            reason = "Direct hunger question addressed to Bluye." if self._direct_hunger_question(low, confidence) else "Playful food sharing is explicit in context."
            return self._finish("HUNGRY" if reaction != "NONE" else "PLAYFUL", 1, reaction, reason, "PLAYFUL", "PLAYFUL", "SHORT" if reaction != "NONE" else "NONE", confidence)

        # Safe reconciliation with validated Stage 2 candidates (e.g. when noisy
        # STT obscures local rules but Gemini accurately detects HUNGRY or playfulness).
        stage2_candidate = interp.reaction_candidate if interp.reaction_candidate in {"LAUGH", "MOCK_ANNOYED", "HUNGRY"} else "NONE"
        if stage2_candidate == "HUNGRY" and float(interp.confidence) >= self.REACTION_CONFIDENCE and intent not in {"VENTING", "EXPLANATION"}:
            return self._finish("HUNGRY", 1, "HUNGRY", "Stage 2 recognized a hunger question or food offer addressed to Bluye.", "PLAYFUL", "PLAYFUL", "SHORT", confidence)

        # The local classifier emits JOKE/TEASE, while older Gemini prompts
        # used HUMOUR/TEASING. Accept both vocabularies so multilingual
        # reactions do not depend on which stage supplied the interpretation.
        playful = affect in {"PLAYFUL", "HUMOUR"} or intent in {"JOKE", "TEASE", "TEASING", "HUMOUR"} or (
            stage2_candidate in {"LAUGH", "MOCK_ANNOYED"}
            and float(interp.confidence) >= self.REACTION_CONFIDENCE
            and intent not in {"INFORMATION", "EXPLANATION", "HELP", "ACTION", "VENTING"}
            and stance not in {"CALM", "SUPPORTIVE", "SYMPATHETIC"}
        )
        if playful:
            reaction = "NONE"
            reason = "Friendly playfulness without a necessary reaction."
            if intent in {"TEASE", "TEASING"}:
                candidate = "MOCK_ANNOYED"
            elif stage2_candidate in {"LAUGH", "MOCK_ANNOYED"} and float(interp.confidence) >= self.REACTION_CONFIDENCE:
                candidate = stage2_candidate
            else:
                candidate = "LAUGH"
            if confidence >= self.REACTION_CONFIDENCE and (self._last_reaction == "NONE" or candidate != self._last_reaction):
                reaction = candidate
                reason = "Clear playful exchange supports a restrained companion reaction."
            return self._finish("PLAYFUL", 2, reaction, reason, "PLAYFUL", "PLAYFUL", "SHORT" if reaction != "NONE" else "NONE", confidence)

        if affect in {"HAPPY", "EXCITED", "PROUD", "RELIEVED"}:
            reaction = "NONE"
            if intent in {"CASUAL_CHAT", "HUMOUR"} and confidence >= self.REACTION_CONFIDENCE and self._last_reaction != "LAUGH":
                reaction = "LAUGH" if affect in {"EXCITED", "HAPPY"} else "PLAYFUL"
            emotion = "EXCITED" if affect == "EXCITED" else "HAPPY"
            return self._finish(emotion, 2 if affect in {"EXCITED", "HAPPY"} else 1, reaction, "Positive news merits measured celebration.", "ENTHUSIASTIC", "PLAYFUL" if reaction != "NONE" else "SPEAKING", "SHORT" if reaction != "NONE" else "NONE", confidence)

        if intent in {"INFORMATION", "EXPLANATION", "HELP", "ACTION"} or affect == "CURIOUS" or stance == "CURIOUS":
            return self._finish("CURIOUS" if affect == "CURIOUS" or stance == "CURIOUS" else "NEUTRAL", 1 if affect == "CURIOUS" else 0, "NONE", "Information request does not need a reaction.", "CURIOUS" if affect == "CURIOUS" else "NATURAL", "SPEAKING", "NONE", confidence)

        return self._finish("NEUTRAL", 0, "NONE", "No deliberate reaction warranted.", "NATURAL", "SPEAKING", "NONE", confidence)

    def _food_playfulness(self, text: str, affect: str, intent: str, confidence: float) -> bool:
        food = any(word in text for word in _FOOD_TERMS)
        sharing = any(phrase in text for phrase in _OFFER_TERMS)
        return food and sharing and confidence >= self.REACTION_CONFIDENCE and affect in {"HAPPY", "PLAYFUL", "HUMOUR", "RELIEVED"} and intent in {"CASUAL_CHAT", "HUMOUR", "TEASING"}

    def _direct_hunger_question(self, text: str, confidence: float) -> bool:
        """Recognize a direct question asking whether Bluye feels hungry."""
        if confidence < self.REACTION_CONFIDENCE:
            return False
        return _matches_hunger_question(text)

    def _explicit_hunger_context(self, text: str) -> bool:
        food = any(word in text for word in _FOOD_TERMS)
        offer = any(phrase in text for phrase in _OFFER_TERMS)
        return _matches_hunger_question(text) or (food and offer)

    def _finish(self, emotion: str, intensity: int, reaction: str,
                reason: str, voice: str, avatar: str, duration: str,
                confidence: float) -> EmotionalDecision:
        # Update suppression memory on every completed turn so a NONE turn resets
        # consecutive-repeat suppression and allows future valid reactions.
        self._last_reaction = reaction
        return EmotionalDecision(emotion, intensity, reaction, reason, voice, avatar, duration, confidence)


__all__ = ["EmotionalController", "EmotionalDecision"]
