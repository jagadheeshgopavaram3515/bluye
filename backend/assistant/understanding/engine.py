"""Cheap, local input understanding for the live conversation path.

This module deliberately does not choose Blueye's response, mood, voice, or
avatar behaviour.  It produces bounded, inspectable user-side signals for the
later emotional controller.  There are no network, model, disk, or command
execution dependencies here.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
from typing import Iterable, Sequence


INTENTS = frozenset({
    "ASK_INFORMATION", "REQUEST_EXPLANATION", "REQUEST_HELP", "SHARE_NEWS",
    "SHARE_EXPERIENCE", "VENT", "JOKE", "TEASE", "REQUEST_ACTION",
    "GREETING", "CASUAL_CHAT", "EXPRESS_DISSATISFACTION", "SEEK_REASSURANCE",
    "UNKNOWN",
})
AFFECTS = frozenset({
    "HAPPY", "SAD", "ANGRY", "FRUSTRATED", "ANXIOUS", "EXCITED",
    "DISAPPOINTED", "RELIEVED", "CURIOUS", "CONFUSED", "PROUD", "HUMOUR",
    "PLAYFUL", "NEUTRAL", "UNKNOWN",
})

_WORD_RE = re.compile(r"[\w'’]+|[^\w\s]", re.UNICODE)
_NEGATIONS = {"not", "no", "never", "isn't", "isnt", "wasn't", "wasnt",
              "don't", "dont", "doesn't", "doesnt", "can't", "cant",
              "couldn't", "couldnt", "won't", "wont", "hardly"}
_INTENSIFIERS = {"really": 0.18, "very": 0.22, "so": 0.14, "extremely": 0.28,
                 "incredibly": 0.28, "absolutely": 0.25, "totally": 0.20,
                 "finally": 0.12}
_CONTRAST = re.compile(r"\b(?:but|however|though|although|yet)\b", re.I)
_TELUGU_SCRIPT = re.compile(r"[\u0c00-\u0c7f]")
_HINDI_SCRIPT = re.compile(r"[\u0900-\u097f]")
_HUMOUR_MARKERS = (
    "haha", "hehe", "lol", "lmao", "funny", "joke", "navvu", "navvuthunna",
    "navvuthunnav", "navvuthunnanu", "navvukuntunna", "navvu vastundhi",
    "navvu vasthundhi", "navvalekapothunna", "navvagatledu", "navvagatledhu",
    "navvostundi", "navvosthundi", "navvostondhi", "jokulu", "funny ga", "funnyga",
    "comedy", "comedy ga", "haa", "hasi", "hassi", "hansi", "hasna", "hansna",
    "has raha hai", "has rahi ho", "has raha hoon", "hasi aa rahi hai",
    "hasi nahi ruk rahi", "hassi nahi ruk rahi", "mazaak", "mazak",
    "funny hai", "bahut funny", "kya comedy hai", "chutkula", "chutkule",
    "\u0c28\u0c35\u0c4d\u0c35\u0c41", "\u0c15\u0c3e\u0c2e\u0c46\u0c21\u0c40",
    "\u0939\u0902\u0938\u0940", "\u0939\u0901\u0938\u0940", "\u092e\u091c\u093c\u093e\u0915",
)
# Indic scripts use agglutinative suffixes/sandhi (e.g. నవ్వాగట్లేదు, జోకులు, ఫన్నీగా,
# हंसते, मज़ाकिया, चुटकुले); match word-start stems without requiring exact suffix match.
_INDIC_HUMOUR_STEMS = (
    "\u0c28\u0c35\u0c4d\u0c35\u0c41",       # నవ్వు*
    "\u0c28\u0c35\u0c4d\u0c35\u0c3e\u0c17", # నవ్వాగ* (నవ్వాగట్లేదు)
    "\u0c28\u0c35\u0c4d\u0c35\u0c4a\u0c38", # నవ్వొస* (నవ్వొస్తుంది/నవ్వొస్తోంది)
    "\u0c28\u0c35\u0c4d\u0c35\u0c3f",       # నవ్వి* (నవ్వించావు/నవ్విస్తున్నావు)
    "\u0c1c\u0c4b\u0c15\u0c41",             # జోకు* (జోకులు)
    "\u0c1c\u0c4b\u0c15\u0c4d",             # జోక్*
    "\u0c2b\u0c28\u0c4d\u0c28\u0c40",       # ఫన్నీ* (ఫన్నీగా)
    "\u0c15\u0c3e\u0c2e\u0c46\u0c21\u0c40", # కామెడీ*
    "\u0c39\u0c3e\u0c38\u0c4d\u0c2f",       # హాస్య*
    "\u0c39\u0c39\u0c39",                   # హహహ
    "\u0c39\u0c3e\u0c39\u0c3e",             # హాహా
    "\u0939\u0902\u0938",                   # हंस* (हंसते, हंसी)
    "\u0939\u0901\u0938",                   # हँस* (हँसते, हँसी)
    "\u092e\u091c\u093c\u093e\u0915",       # मज़ाक*
    "\u092e\u091c\u093e\u0915",             # मजाक*
    "\u091a\u0941\u091f\u0915\u0941",       # चुटकु* (चुटकुला/चुटकुले)
    "\u091c\u094b\u0915",                   # जोक*
    "\u092b\u0928\u0940",                   # फनी*
    "\u0915\u0949\u092e\u0947\u0921\u0940", # कॉमेडी*
    "\u0939\u093e\u0939\u093e",             # हाहा*
)
_INDIC_HUMOUR_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(s) for s in _INDIC_HUMOUR_STEMS) + r")"
)

_AFFECT_MARKERS = {
    "HAPPY": ("happy", "glad", "great", "good", "wonderful", "amazing", "love"),
    "SAD": ("sad", "lonely", "empty", "hopeless", "miserable", "crying", "hurt", "bad day", "terrible day", "nothing worked out", "badha ga undhi", "chala badha", "bura lag raha", "bahut bura lag", "\u0c2c\u0c3e\u0c27", "\u0c2c\u0c3e\u0c27\u0c17\u0c3e", "\u0926\u0941\u0916\u0940", "\u092c\u0941\u0930\u093e \u0932\u0917"),
    "ANGRY": ("angry", "furious", "rage", "hate", "pissed", "shut up", "kopam", "kopam vastundhi", "kopam vachindhi", "chala kopam", "chiraku", "chirakuga undhi", "visugu", "manduthundhi", "kaaluthundhi", "gussa", "gussa aa raha hai", "mujhe gussa aa raha hai", "bahut gussa", "chid", "chidh raha hoon", "pareshan", "irritate ho raha hoon", "tang aa gaya", "bakwaas", "\u0c15\u0c4b\u0c2a\u0c02", "\u0c1a\u0c3f\u0c30\u0c3e\u0c15\u0c41", "\u0917\u0941\u0938\u094d\u0938\u093e", "\u092a\u0930\u0947\u0936\u093e\u0928"),
    "FRUSTRATED": ("frustrated", "stuck", "annoyed", "bug", "not working", "nothing is working", "trying for hours", "failing", "failed", "failure", "another error", "work avvatledu", "try chesa", "irritate avuthunna", "chiraku teppisthunnav", "naku chala kopam vastundhi", "bro, naku very irritating ga undhi"),
    "ANXIOUS": ("anxious", "worried", "nervous", "scared", "afraid", "stress"),
    "EXCITED": ("excited", "thrilled", "pumped", "can't wait", "cannot wait"),
    "DISAPPOINTED": ("disappointed", "let down", "expected better", "failed my interview"),
    "RELIEVED": ("relieved", "finally", "it works", "fixed it", "worked"),
    "CURIOUS": ("wonder", "curious", "why", "how", "what is", "tell me about"),
    "CONFUSED": ("confused", "don't understand", "doesn't make sense", "lost"),
    "PROUD": ("proud", "achieved", "accomplished"),
    "HUMOUR": _HUMOUR_MARKERS,
    "PLAYFUL": ("tease", "kidding", "silly", "roast", "naughty", "dumber", "useless", "rey", "ra", "pichi", "vedhava", "enti ra", "em comedy ra", "comedy fellow", "comedy piece", "joker", "peddha joker", "pedda joker", "yaar", "pagal", "nautanki", "natak", "kya yaar", "shaitaan", "mazaak kar raha hai", "bewakoof", "dimaag kahan", "panikiravu", "paniki ravu", "waste fellow"),
}
_CASUAL_VOCATIVES = frozenset({"rey", "ra", "yaar", "kya yaar"})
# Indic playful/teasing tokens (Hindi + Telugu) evaluated with sentence context:
# - Unambiguous playful words work directly when not distressed/negated.
# - General roast/insult words require assistant-directed 2nd-person context
#   (e.g. तुम/तू/ब्लू/నువ్వు/నీవు/డ్రాగన్) without distress/negation.
_INDIC_PLAYFUL_DIRECT = (
    # Hindi Devanagari
    "\u091c\u094b\u0915\u0930",             # जोकर
    "\u0928\u094c\u091f\u0902\u0915\u0940", # नौटंकी
    "\u0936\u0948\u0924\u093e\u0928",       # शैतान
    # Telugu script
    "\u0c1c\u0c4b\u0c15\u0c30\u0c4d",       # జోకర్
    "\u0c15\u0c3e\u0c2e\u0c46\u0c21\u0c40 \u0c2a\u0c40\u0c38", # కామెడీ పీస్ / కామెడీ పీసు
    "\u0c2a\u0c28\u0c3f\u0c15\u0c3f\u0c30\u0c3e\u0c28\u0c3f", # పనికిరాని
    "\u0c2a\u0c28\u0c3f\u0c15\u0c3f\u0c30\u0c3e\u0c35\u0c41", # పనికిరావు
    "\u0c2a\u0c3f\u0c1a\u0c4d\u0c1a\u0c3f", # పిచ్చి
    "\u0c35\u0c46\u0c27\u0c35",             # వెధవ
    "\u0c2c\u0c1a\u0c4d\u0c1a\u0c3e",       # బచ్చా
)
_INDIC_PLAYFUL_DIRECTED = (
    # Hindi Devanagari
    "\u092c\u0947\u0935\u0915\u0942\u092b", # बेवकूफ
    "\u092a\u093e\u0917\u0932",             # पागल
    "\u092f\u0942\u091c\u0932\u0947\u0938", # यूजलेस
    "\u0935\u0947\u0938\u094d\u091f",       # वेस्ट
    "\u0917\u0902\u0926\u093e",             # गंदा
    "\u0928\u093e\u091f\u0915",             # नाटक
    "\u092c\u0915\u0935\u093e\u0938",       # बकवास
    # Telugu script
    "\u0c35\u0c47\u0c38\u0c4d\u0c1f\u0c4d", # వేస్ట్
    "\u0c30\u0c4b\u0c38\u0c4d\u0c1f\u0c4d", # రోస్ట్
    "\u0c2f\u0c42\u0c1c\u0c4d\u0c32\u0c46\u0c38\u0c4d", # యూజ్లెస్
    "\u0c21\u0c2e\u0c4d\u0c2e\u0c30\u0c4d", # డమ్మర్
    "\u0c38\u0c3f\u0c32\u0c4d\u0c32\u0c40", # సిల్లీ
)
_SECOND_PERSON_RE = re.compile(
    r"(?<!\w)(?:you|nuvvu|nee|neeku|tum|tumhe|tu|aap|blueye|bluye|"
    r"\u0924\u0941\u092e|\u0924\u0942|\u0924\u0941\u092e\u094d\u0939\u0947\u0902|\u0906\u092a|"
    r"\u0c28\u0c41\u0c35\u0c4d\u0c35\u0c41|\u0c28\u0c40\u0c35\u0c41|\u0c28\u0c40\u0c15\u0c41|\u0c28\u0c3f\u0c28\u0c4d\u0c28\u0c41|"
    r"\u0c2c\u0c4d\u0c32\u0c42[\u0c2f\u0c3f\u0c40]*|\u0c21\u0c4d\u0c30\u0c3e\u0c17\u0c28\u0c4d|\u092c\u094d\u0932\u0942[\u0908]?|\u0921\u094d\u0930\u0948\u0917\u0928)(?!\w)"
)
_INDIC_DISTRESS_CONTEXT = ("\u0917\u0941\u0938\u094d\u0938\u093e", "\u092a\u0930\u0947\u0936\u093e\u0928", "\u092c\u0941\u0930\u093e \u0932\u0917", "\u0c15\u0c4b\u0c2a\u0c02", "\u0c1a\u0c3f\u0c30\u0c3e\u0c15\u0c41", "\u0c2c\u0c3e\u0c27")
_INDIC_NEGATIONS = ("\u0928\u0939\u0940\u0902", "\u092e\u0924", "\u0c15\u0c3e\u0c26\u0c41")


@dataclass(frozen=True)
class ConversationTurn:
    role: str
    text: str


@dataclass(frozen=True)
class Affect:
    primary: str = "UNKNOWN"
    secondary: str | None = None
    intensity: float = 0.0


@dataclass(frozen=True)
class SignalFlags:
    humour: bool = False
    sarcasm: bool = False
    playful_teasing: bool = False
    negation_detected: bool = False
    intensifier_detected: bool = False
    contrast_detected: bool = False


@dataclass(frozen=True)
class InputInterpretation:
    intent: str = "UNKNOWN"
    user_affect: Affect = field(default_factory=Affect)
    signals: SignalFlags = field(default_factory=SignalFlags)
    confidence: float = 0.0
    ambiguity: str = "HIGH"
    evidence: tuple[str, ...] = ()
    context_used: bool = False
    source: str = "RULES"
    language: str = "unknown"

    def __post_init__(self) -> None:
        if self.intent not in INTENTS:
            raise ValueError(f"unknown intent: {self.intent}")
        if self.user_affect.primary not in AFFECTS:
            raise ValueError(f"unknown affect: {self.user_affect.primary}")
        object.__setattr__(self, "confidence", max(0.0, min(1.0, float(self.confidence))))
        object.__setattr__(self, "ambiguity", self.ambiguity.upper())

    def to_dict(self) -> dict:
        return asdict(self)


def _clean(text: str | None) -> str:
    return " ".join((text or "").strip().lower().split())


def _language(text: str) -> str:
    if _TELUGU_SCRIPT.search(text):
        return "te"
    if _HINDI_SCRIPT.search(text):
        return "hi"
    te = ("navvu", "navu", "navvagat", "navvost", "jokulu", "kopam", "chiraku", "chesthunnav", "chesthunna", "vastundhi", "matladutunnav", "chusthe", "ivvali", "peddha", "pedda", "pichi", "panikiravu", "comedy piece", "funny ga", "badha ga", "naaku help", "aakali", "aakales", "haa")
    hi = ("hasi", "hassi", "hansi", "hasna", "hansna", "gussa", "mazaak", "mazak", "chutkula", "chutkule", "yaar", "bahut", "mujhe", "dimaag", "bewakoof", "bura lag", "bhookh", "pareshan")
    te_count = sum(_has_marker(text, marker) for marker in te)
    hi_count = sum(_has_marker(text, marker) for marker in hi)
    if te_count > hi_count and te_count:
        return "te"
    if hi_count > te_count and hi_count:
        return "hi"
    return "en" if text else "unknown"


def _has_marker(text: str, marker: str) -> bool:
    if " " in marker or "'" in marker:
        return marker in text
    return re.search(rf"(?<!\w){re.escape(marker)}(?!\w)", text) is not None


def _negated(text: str, marker: str) -> bool:
    if not _has_marker(text, marker):
        return False
    tokens = _WORD_RE.findall(text)
    wanted = marker.split()
    for i in range(len(tokens)):
        if tokens[i:i + len(wanted)] == wanted:
            window = {t.lower() for t in tokens[max(0, i - 3):i]}
            return bool(window & _NEGATIONS)
    return False


class InputUnderstandingEngine:
    """Deterministic, bounded conversational interpretation."""

    def interpret(self, text: str | None,
                  context: Sequence[ConversationTurn | dict] | None = None
                  ) -> InputInterpretation:
        raw = (text or "").strip()
        value = _clean(raw)
        if not value:
            return InputInterpretation()

        context_text = " ".join(
            _clean(item.text if isinstance(item, ConversationTurn) else item.get("text", ""))
            for item in (context or [])[-6:]
        ).strip()
        context_used = bool(context_text)
        tokens = _WORD_RE.findall(value)
        negation = any(t in _NEGATIONS for t in tokens)
        intensifier = any(t in _INTENSIFIERS for t in tokens)
        contrast = bool(_CONTRAST.search(value))
        sarcasm = bool(re.search(
            r"\b(?:yeah right|sure,? great|as if)\b|\.\.\.$|"
            r"\b(?:great|awesome|wonderful|wow),?\s*(?:[\w ]+?\.?\s+)?another\s+\w+\b|"
            r"\banother\s+error\b|\bjust what i needed\b",
            value,
        ))
        indic_humour = _INDIC_HUMOUR_RE.findall(value)
        humour = any(_has_marker(value, m) for m in ("haha", "hehe", "lol", "lmao", "funny", "joke")) or "😂" in raw or "🤣" in raw
        humour = humour or bool(indic_humour) or any(_has_marker(value, m) for m in _HUMOUR_MARKERS)
        humour = humour or bool(re.search(
            r"\b(?:logic|acting|overaction)\b.{0,18}\b(?:award|funny|hasi|navvu)|"
            r"\b(?:you|nuvvu|tum)\b.{0,12}\b(?:comedian|joker|comedy|funny)\b|"
            r"\b(?:kya|em|enti)\b.{0,10}\b(?:comedian|comedy)\b", value))
        has_second_person = bool(_SECOND_PERSON_RE.search(value))
        has_distress_ctx = any(d in value for d in _INDIC_DISTRESS_CONTEXT) or any(neg in value for neg in _INDIC_NEGATIONS)
        indic_tease_hits = [
            m for m in _INDIC_PLAYFUL_DIRECT
            if (m in value if " " in m else _has_marker(value, m)) and not _negated(value, m) and not has_distress_ctx
        ]
        if has_second_person and not has_distress_ctx:
            indic_tease_hits.extend(
                m for m in _INDIC_PLAYFUL_DIRECTED
                if _has_marker(value, m) and not _negated(value, m)
            )
        # Serious hostility check: genuine hostility markers stay non-playful.
        serious_hostility = any(h in value for h in ("\u0928\u092b\u0930\u0924", "\u091a\u0941\u092a \u0930\u0939", "shut up", "i hate you"))
        if serious_hostility:
            indic_tease_hits = []

        # Humour addressed to the assistant is not automatically teasing:
        # "You are really funny" should laugh, while explicit insults/joker
        # language can still produce a playful/mock-annoyed reaction.
        teasing = any(_has_marker(value, m) for m in _AFFECT_MARKERS["PLAYFUL"]) or bool(indic_tease_hits)

        scores: dict[str, float] = {name: 0.0 for name in AFFECTS}
        evidence: list[str] = []
        matched_humour = 0
        for affect, markers in _AFFECT_MARKERS.items():
            for marker in markers:
                if _has_marker(value, marker):
                    if _negated(value, marker):
                        evidence.append(f"negated:{marker}")
                        scores[affect] -= 0.55
                    else:
                        scores[affect] += 1.0
                        evidence.append(f"marker:{marker}")
                        if affect == "HUMOUR":
                            matched_humour += 1
        # Credit Indic humour stems when exact whole-word HUMOUR markers didn't already count them.
        if len(indic_humour) > matched_humour:
            extra_stems = len(indic_humour) - matched_humour
            scores["HUMOUR"] += float(extra_stems)
            evidence.extend(f"stem:{s}" for s in indic_humour[:extra_stems])
        if indic_tease_hits:
            for hit in indic_tease_hits:
                scores["PLAYFUL"] += 1.0
                evidence.append(f"playful_indic:{hit}")
            # "కామెడీ పీస్" is a Telugu teasing phrase rather than pure humour
            if "\u0c15\u0c3e\u0c2e\u0c46\u0c21\u0c40 \u0c2a\u0c40\u0c38" in indic_tease_hits and scores["HUMOUR"] > 0:
                scores["HUMOUR"] = max(0.0, scores["HUMOUR"] - 1.0)
            # Directed playful Hindi teasing overrides bare बकवास-as-anger noise
            if "\u092c\u0915\u0935\u093e\u0938" in indic_tease_hits:
                scores["ANGRY"] = max(0.0, scores["ANGRY"] - 1.0)

        if humour:
            scores["HUMOUR"] += 0.8
        if teasing:
            scores["PLAYFUL"] += 0.7 if indic_tease_hits else 0.6
        if sarcasm:
            scores["HAPPY"] -= 0.45
            scores["FRUSTRATED"] += 0.25
            evidence.append("sarcasm-indicator")

        if _has_marker(value, "nothing worked out"):
            scores["RELIEVED"] -= 1.0
        if _has_marker(value, "failed my interview"):
            scores["DISAPPOINTED"] += 0.6

        # In contrast clauses, the latter clause usually carries the current stance.
        if contrast:
            evidence.append("contrast")
            parts = _CONTRAST.split(value)
            if len(parts) > 1:
                latter = parts[-1]
                for affect, markers in _AFFECT_MARKERS.items():
                    if any(_has_marker(latter, m) for m in markers):
                        scores[affect] += 0.45

        if intensifier:
            boost = min(0.30, max((_INTENSIFIERS.get(t, 0.0) for t in tokens), default=0.0))
            for affect in scores:
                if scores[affect] > 0:
                    scores[affect] += boost
            evidence.append("intensifier")

        # Context supplies only bounded conversational evidence, never persistent memory.
        if context_used and "finally" in value and any(w in context_text for w in ("debug", "fix", "issue", "bug")):
            scores["RELIEVED"] += 1.1
            scores["HAPPY"] += 0.45
            evidence.append("context:completed-prior-problem")
        if context_used and (value.startswith("whatever") or value in {"it doesn't matter", "fine"}) and any(w in context_text for w in ("terrible", "awful", "bad day", "terrible day", "upset")):
            scores["SAD"] += 0.75
            scores["DISAPPOINTED"] += 0.35
            evidence.append("context:withdrawal-after-distress")

        intent = self._intent(value, raw, scores, context_text)
        ranked = sorted(((score, affect) for affect, score in scores.items() if score > 0), reverse=True)
        if not ranked:
            primary, secondary = "UNKNOWN", None
        else:
            primary = ranked[0][1]
            secondary = ranked[1][1] if len(ranked) > 1 and ranked[1][0] >= 0.9 else None
        if primary == "UNKNOWN" and len(tokens) <= 3:
            intensity = 0.0
        else:
            intensity = min(1.0, 0.35 + 0.12 * len(evidence) + (0.12 if intensifier else 0.0))
        strength = ranked[0][0] if ranked else 0.0
        confidence = min(0.96, 0.35 + 0.12 * strength + (0.10 if context_used and evidence else 0.0))
        if primary == "UNKNOWN" or (secondary and ranked[0][0] - ranked[1][0] < 0.25):
            confidence = min(confidence, 0.55)
        ambiguity = "LOW" if confidence >= 0.78 else "MEDIUM" if confidence >= 0.55 else "HIGH"
        source = "RULES_AND_CONTEXT" if context_used else "RULES"
        signals = SignalFlags(humour, sarcasm, teasing, negation, intensifier, contrast)
        return InputInterpretation(intent, Affect(primary, secondary, intensity), signals,
                                   confidence, ambiguity, tuple(dict.fromkeys(evidence)),
                                   context_used, source, _language(value))

    @staticmethod
    def _intent(value: str, raw: str, scores: dict[str, float], context: str) -> str:
        if re.search(r"\b(hi|hey|hello|good morning|good night)\b", value):
            return "GREETING"
        if re.search(r"\b(open|close|play|start|stop|navigate|set|remind|call)\b", value):
            return "REQUEST_ACTION"
        if re.search(r"\b(explain|what does|how does|teach me|meaning of)\b", value):
            return "REQUEST_EXPLANATION"
        if re.search(r"\b(?:you|nuvvu|nee|tum|tu)\b", value) and re.search(r"\b(?:dumber|useless|silly|roast|tease|joker|bewakoof|pagal|pichi|panikiravu|waste)\b", value):
            return "TEASE"
        if _SECOND_PERSON_RE.search(value) and any((m in value if " " in m else _has_marker(value, m)) for m in _INDIC_PLAYFUL_DIRECT + _INDIC_PLAYFUL_DIRECTED) and scores.get("PLAYFUL", 0) > 0:
            return "TEASE"
        if (value.endswith("?") and not (scores.get("HUMOUR", 0) > 0 or "😂" in raw or "🤣" in raw)) or re.match(r"^(what|why|when|where|who|which|how)\b", value):
            return "ASK_INFORMATION"
        if re.search(r"\b(i want to tell|i have something to tell|let me tell)\b", value):
            return "SHARE_EXPERIENCE"
        if re.search(r"\b(help|assist|stuck|can you)\b", value):
            return "REQUEST_HELP"
        if scores.get("HUMOUR", 0) > 0 or "😂" in raw or "🤣" in raw:
            non_vocative_playful = any(
                m not in _CASUAL_VOCATIVES and _has_marker(value, m) and not _negated(value, m)
                for m in _AFFECT_MARKERS["PLAYFUL"]
            ) or (scores.get("PLAYFUL", 0) > 0 and _SECOND_PERSON_RE.search(value) is not None and any((m in value if " " in m else _has_marker(value, m)) for m in _INDIC_PLAYFUL_DIRECT + _INDIC_PLAYFUL_DIRECTED))
            return "TEASE" if _SECOND_PERSON_RE.search(value) and non_vocative_playful else "JOKE"
        if scores.get("PLAYFUL", 0) > 0 and _SECOND_PERSON_RE.search(value):
            return "TEASE"
        if scores.get("FRUSTRATED", 0) > 0 or scores.get("ANGRY", 0) > 0 or scores.get("DISAPPOINTED", 0) > 0:
            return "EXPRESS_DISSATISFACTION"
        if scores.get("SAD", 0) > 0 or scores.get("ANXIOUS", 0) > 0:
            return "SEEK_REASSURANCE" if re.search(r"\b(help|what should|need you|alone)\b", value) else "VENT"
        if re.search(r"\b(i need|i want|please)\b", value):
            return "REQUEST_HELP"
        if re.search(r"\b(i (got|passed|finished|fixed|made|launched)|finally)\b", value):
            return "SHARE_NEWS"
        if re.search(r"\b(i am|i'm|ive|i've|my day|today)\b", value):
            return "SHARE_EXPERIENCE"
        if len(value.split()) <= 2:
            return "UNKNOWN"
        return "CASUAL_CHAT"


__all__ = ["AFFECTS", "INTENTS", "Affect", "ConversationTurn", "InputInterpretation", "InputUnderstandingEngine", "SignalFlags"]
