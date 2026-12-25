"""Lightweight stance-to-response alignment checks."""
from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class GuardResult:
    reply: str
    intervened: bool = False
    reasons: tuple[str, ...] = ()


_CALM_SUPPORTIVE_PATTERNS = (
    # These target complete, unambiguously hostile or physically aggressive
    # phrases.  Generic negative words are intentionally excluded so that
    # technical terms such as "dumb terminal" and harmless metaphors survive.
    (re.compile(r"\bfry what's left of your brain\b", re.I), "take a short break"),
    (re.compile(r"\b(?:melt|fry|burn|sing(?:e|ed|ing))\s+(?:your|the)\s+(?:brain|keyboard|screen)\b", re.I), "take a short break"),
    (re.compile(r"\b(?:you(?:'ve| have) been|you are|you're) doing it wrong\b", re.I), "let's slow down and trace it carefully"),
    (re.compile(r"\bbefore you throw (?:it|the (?:monitor|screen|keyboard)) (?:out the window|across the room|at the wall)\b", re.I), "before this gets worse"),
    (re.compile(r"\bthrow (?:your|the) (?:computer|monitor|screen|keyboard) through the window\b", re.I), "take a short break"),
    (re.compile(r"\bpunch a hole in (?:the )?(?:screen|monitor|wall)\b", re.I), "step away from the screen"),
    (re.compile(r"\bput (?:a )?fist through (?:the )?(?:screen|monitor)\b", re.I), "step away from the screen"),
    (re.compile(r"\bput (?:your|a) fist through it\b", re.I), "step away from the screen"),
    (re.compile(r"\bburn a hole in (?:the )?(?:desk|table|screen)\b", re.I), "take a short break"),
    (re.compile(r"\bput your head straight through the monitor\b", re.I), "step back from the monitor"),
    (re.compile(r"\bput your head through the monitor\b", re.I), "step back from the monitor"),
    (re.compile(r"\bchew your (?:own )?hand off\b", re.I), "take a short break"),
    (re.compile(r"\brots your brain(?: completely)?\b", re.I), "wears you down"),
    (re.compile(r"\bsmashing the screen\b", re.I), "getting overwhelmed"),
    (re.compile(r"\b(?:you(?:'re| are)\s+)?(?:a\s+)?(?:stupid idiot|useless fool|idiot|useless)\b", re.I), "let's keep this constructive"),
    (re.compile(r"\bit's your fault\b|\byou caused this\b|\bthat's what happens when you\b", re.I), "we can work through the cause"),
)
_PLAYFUL_HOSTILITY = re.compile(r"\b(stupid idiot|worthless|pathetic|shut up|i(?:'ll| will) hurt|destroy you)\b", re.I)


def align_response(reply: str, stance: str, *, user_affect: str = "",
                   response_tone: str = "", context: str = "") -> GuardResult:
    """Return the original reply unless a clear contradiction is detected."""
    original = (reply or "").strip()
    if not original:
        return GuardResult(original)
    stance = (stance or "NEUTRAL").upper()
    # These inputs are deliberately advisory.  Stance remains authoritative;
    # affect/tone/context only make the decision auditable and extensible.
    _ = (user_affect, response_tone, context)
    patterns = _CALM_SUPPORTIVE_PATTERNS if stance in {"CALM", "SUPPORTIVE", "SYMPATHETIC"} else ()
    updated = original
    reasons: list[str] = []
    for pattern, replacement in patterns:
        if pattern.search(updated):
            updated = pattern.sub(replacement, updated)
            reasons.append("stance_contradiction")
    if stance == "PLAYFUL" and _PLAYFUL_HOSTILITY.search(updated):
        updated = _PLAYFUL_HOSTILITY.sub("let's keep the banter friendly", updated)
        reasons.append("playful_hostility")
    if not reasons:
        return GuardResult(original)
    updated = re.sub(r"\s{2,}", " ", updated).strip()
    return GuardResult(updated, True, tuple(dict.fromkeys(reasons)))


__all__ = ["GuardResult", "align_response"]
