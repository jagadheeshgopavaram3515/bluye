"""
API bridge helpers (ADDITIVE — Bluye v1.0 is frozen).

This module adds NOTHING to the conversation pipeline, the SYSTEM_PROMPT, memory,
STT/TTS or Gemini calls. It only post-processes the ONE reply the existing
GeminiClient already produced, into the small structured fields the avatar
frontend needs:

    emotion  — one of the 8 approved names (derived locally, NO Gemini call)
    language — en | hi | te (detected from the reply's script, NO Gemini call)
    mode     — normal | beast (pure server-side state, NOT an LLM decision)

Nothing here calls Gemini. Emotion/language are computed from the user message +
the already-generated reply, so the number of API calls is unchanged.
"""
from __future__ import annotations

import re
import threading

# ---- approved emotion vocabulary (do NOT extend) ----------------------------
APPROVED_EMOTIONS = {
    "neutral", "listening", "thinking", "happy",
    "playful", "sad", "angry", "goodbye",
}

# ---- beast mode (server-side state, NOT an LLM decision) ---------------------
_BEAST_ON_CMDS = (
    "beast mode on", "activate beast mode", "beast mode activate", "beast mode activation",
    "enter beast mode", "go beast", "beast on",
)
_BEAST_OFF_CMDS = (
    "beast mode off", "deactivate beast mode", "beast mode deactivate",
    "beast mode deactivation", "back to normal", "exit beast mode", "stop beast mode",
    "turn off beast", "beast off", "normal mode", "deactivate beast",
)


class BeastState:
    """Process-wide beast-mode flag. Thread-safe; no effect on the LLM."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._on = False

    @property
    def mode(self) -> str:
        with self._lock:
            return "beast" if self._on else "normal"

    def set(self, on: bool) -> None:
        with self._lock:
            self._on = on


# ---- music / navigation voice intent (UI panels show only when asked) -------
_MUSIC_ON = re.compile(
    r"\b(play|start|put on|resume)\b[^.]*\b(music|song|songs|playlist|tunes)\b|\bmusic on\b", re.I)
_MUSIC_OFF = re.compile(
    r"\b(stop|pause|turn off|kill|mute)\b[^.]*\b(music|song|playlist|tunes)\b|\bmusic off\b", re.I)
_NAV_STOP = re.compile(
    r"\b(?:stop navigation|stop showing (?:the )?map|close maps?|hide maps?)\b|"
    r"(?:నావిగేషన్ ఆపు|మ్యాప్ మూసివేయి|రూట్ ఆపు)|"
    r"(?:नेविगेशन बंद करो|मैप बंद करो|रूट बंद करो)",
    re.I,
)
_NAV_STOP_EXTRA = re.compile(
    r"\b(?:stop|exit|close|cancel|hide|end)\s+(?:the\s+)?(?:navigation|nav|maps?|route|directions?)\b|"
    r"\b(?:stop showing|close|hide)\s+(?:the\s+)?maps?\b|"
    r"\b(?:navigation|nav|maps?|route|directions?)\s+(?:off|stop|exit|close|cancel|hide|end)\b|"
    r"(?:\u0c28\u0c3e\u0c35\u0c3f\u0c17\u0c47\u0c37\u0c28\u0c4d \u0c06\u0c2a\u0c41|\u0c2e\u0c4d\u0c2f\u0c3e\u0c2a\u0c4d \u0c2e\u0c42\u0c38\u0c3f\u0c35\u0c47\u0c2f\u0c3f|\u0c2e\u0c4d\u0c2f\u0c3e\u0c2a\u0c4d \u0c06\u0c2a\u0c41|\u0c30\u0c42\u0c1f\u0c4d \u0c06\u0c2a\u0c41|\u0c26\u0c3e\u0c30\u0c3f \u0c06\u0c2a\u0c41)|"
    r"(?:\u0928\u0947\u0935\u093f\u0917\u0947\u0936\u0928 \u092c\u0902\u0926 \u0915\u0930\u094b|\u0928\u0948\u0935\u093f\u0917\u0947\u0936\u0928 \u092c\u0902\u0926 \u0915\u0930\u094b|\u092e\u0948\u092a \u092c\u0902\u0926 \u0915\u0930\u094b|\u0930\u0942\u091f \u092c\u0902\u0926 \u0915\u0930\u094b|\u0930\u093e\u0938\u094d\u0924\u093e \u092c\u0902\u0926 \u0915\u0930\u094b)",
    re.I,
)
_NAV_START_PATTERNS = (
    re.compile(r"\b(?:navigate|route)\s+to\s+(?P<destination>.+)$", re.I),
    re.compile(r"\btake\s+me\s+to\s+(?P<destination>.+)$", re.I),
    re.compile(r"\bmap\s+my\s+way\s+to\s+(?P<destination>.+)$", re.I),
    re.compile(r"\bshow\s+(?:me\s+)?(?:the\s+)?route\s+to\s+(?P<destination>.+)$", re.I),
    re.compile(r"(?:దారి చూపించు|నన్ను తీసుకెళ్ళు|నన్ను తీసుకెళ్లు|రూట్ చూపించు)\s*(?P<destination>.*)$", re.I),
    re.compile(r"(?:मुझे ले चलो|रास्ता दिखाओ|नेविगेट करो)\s*(?P<destination>.*)$", re.I),
)
_NAV_OPEN = re.compile(r"(?:మ్యాప్ ఓపెన్ చేయి|मैप खोलो)", re.I)
_LEGACY_NAV_ON = re.compile(
    r"\b(navigation|directions?|show (me )?(the )?maps?|open (the )?maps?|"
    r"where is|how do i get to)\b",
    re.I,
)


def _clean_destination(value: str) -> str:
    destination = (value or "").strip(" \t\r\n.,!?।")
    # Natural requests often append their origin. The mock route always starts
    # at Attapur, so this suffix is not part of the destination label.
    destination = re.sub(r"\s+from\s+(?:my\s+)?(?:home|current location)\s*$", "", destination, flags=re.I)
    return destination.strip()


def detect_navigation_intent(message: str) -> dict | None:
    """Return a deterministic mock-navigation command without calling Gemini.

    Results are ``{"action": "start", "destination": ...}`` or
    ``{"action": "stop"}``. Bare map-open commands use the demo destination so
    the fixed route remains useful even when no destination was spoken.
    """
    text = (message or "").strip()
    if not text:
        return None
    if _NAV_STOP.search(text) or _NAV_STOP_EXTRA.search(text):
        return {"action": "stop"}
    for pattern in _NAV_START_PATTERNS:
        match = pattern.search(text)
        if match:
            destination = _clean_destination(match.groupdict().get("destination", ""))
            return {"action": "start", "destination": destination or "Mini Tirupati"}
    if _NAV_OPEN.search(text):
        return {"action": "start", "destination": "Mini Tirupati"}
    return None


def detect_ui_intent(message: str) -> dict:
    """Return dashboard UI flags to flip from a spoken request (music/maps).

    e.g. {"music_active": True}, {"nav_active": True}, {"music_active": False}.
    Empty dict if the message implies no UI change. Deterministic; no Gemini.
    """
    t = message or ""
    out: dict = {}
    if _MUSIC_OFF.search(t):
        out["music_active"] = False
    elif _MUSIC_ON.search(t):
        out["music_active"] = True
    navigation = detect_navigation_intent(t)
    if navigation:
        out["nav_active"] = navigation["action"] == "start"
    elif _LEGACY_NAV_ON.search(t):
        # Preserve the pre-existing panel-only behavior for broad conversational
        # map questions that are not explicit mock-route commands.
        out["nav_active"] = True
    return out


def detect_beast_command(message: str) -> str | None:
    """Return 'activate' / 'deactivate' if the message is a beast command, else None.

    Deterministic and case-insensitive — runs BEFORE any Gemini call, so a beast
    toggle never spends an API call.
    """
    t = (message or "").strip().lower()
    # Check OFF first so "beast mode off" never matches an ON substring.
    if any(c in t for c in _BEAST_OFF_CMDS):
        return "deactivate"
    if any(c in t for c in _BEAST_ON_CMDS):
        return "activate"
    return None


# ---- Android companion commands (Bluye V2) ----------------------------------
# Deterministic, pre-Gemini. Each maps a spoken command to a lightweight JSON
# action the phone executes. Patterns are conservative (require the media noun /
# a command structure) so ordinary conversation is never hijacked.
_PH_VOL_UP = re.compile(r"\b(?:volume up|turn (?:it |the )?(?:volume )?up|increase (?:the )?volume|louder|raise (?:the )?volume)\b", re.I)
_PH_VOL_DOWN = re.compile(r"\b(?:volume down|turn (?:it |the )?(?:volume )?down|decrease (?:the )?volume|lower (?:the )?volume|quieter|softer)\b", re.I)
_PH_NEXT = re.compile(r"\b(?:next\s+(?:song|track)|skip(?:\s+(?:this|the)\s+(?:song|track))?|play next)\b", re.I)
_PH_PREV = re.compile(r"\b(?:previous\s+(?:song|track)|last song|go back a (?:song|track)|play previous)\b", re.I)
_PH_PAUSE = re.compile(r"\b(?:pause(?:\s+(?:the\s+)?(?:music|song|playback))?)\b", re.I)
_PH_RESUME = re.compile(r"\b(?:resume(?:\s+(?:the\s+)?(?:music|song))?|unpause|continue (?:the )?(?:music|song))\b", re.I)
_PH_STOP = re.compile(r"\bstop\s+(?:the\s+)?(?:music|song|playback)\b", re.I)
_PH_PLAY = re.compile(r"\b(?:play\s+(?:some\s+|the\s+|a\s+)?(?:music|songs?)|start (?:the )?music|put on (?:some )?music)\b", re.I)
_PH_ANSWER = re.compile(r"\b(?:answer(?: the call)?|pick up|accept the call|take the call)\b", re.I)
_PH_END = re.compile(r"\b(?:hang up|end (?:the )?call|drop the call|cut the call)\b", re.I)
_PH_REJECT = re.compile(r"\b(?:reject(?: it| the call)?|decline(?: the call)?|ignore the call)\b", re.I)
_PH_CALL = re.compile(
    r"^(?:hey\s+)?(?:bluye[,\s]+)?(?:can you\s+|please\s+)?"
    r"(?:call|dial|phone|ring)\s+"
    r"(?P<who>(?:\+?\d[\d\s-]{4,20}|[a-z][\w .'-]{0,40}))$",
    re.I,
)
_PH_BATTERY = re.compile(r"\b(?:battery|how much (?:battery|charge)|phone charge|charge level)\b", re.I)
_PH_WHO = re.compile(r"^who(?:'s| is)\s+(?P<who>[a-z][\w .'-]{0,40})\??$", re.I)
# Targets that are pronouns/time words are never a contact to dial.
_NOT_A_NAME = {"you", "me", "him", "her", "them", "back", "later", "again",
               "now", "someone", "somebody", "up"}


def detect_phone_command(message: str) -> dict | None:
    """Map a spoken command to an Android companion action, or None.

    Returns ``{"action": str, "params": dict}``. Deterministic; runs before Gemini
    so a media/call/battery command never spends an LLM call.
    """
    t = (message or "").strip()
    if not t:
        return None
    # Music (specific volume/next/prev before generic play/pause).
    if _PH_VOL_UP.search(t):
        return {"action": "music.volume_up", "params": {}}
    if _PH_VOL_DOWN.search(t):
        return {"action": "music.volume_down", "params": {}}
    if _PH_NEXT.search(t):
        return {"action": "music.next", "params": {}}
    if _PH_PREV.search(t):
        return {"action": "music.previous", "params": {}}
    if _PH_STOP.search(t):
        return {"action": "music.stop", "params": {}}
    if _PH_PAUSE.search(t):
        return {"action": "music.pause", "params": {}}
    if _PH_RESUME.search(t):
        return {"action": "music.resume", "params": {}}
    if _PH_PLAY.search(t):
        return {"action": "music.play", "params": {}}
    # Calls (end/answer/reject before "call <name>").
    if _PH_ANSWER.search(t):
        return {"action": "call.answer", "params": {}}
    if _PH_END.search(t):
        return {"action": "call.end", "params": {}}
    if _PH_REJECT.search(t):
        return {"action": "call.reject", "params": {}}
    m = _PH_CALL.search(t)
    if m:
        who = m.group("who").strip(" ?.")
        first = who.split()[0].lower() if who.split() else ""
        if first and first not in _NOT_A_NAME:  # "call you later" -> not a dial
            return {"action": "call.dial", "params": {"target": who}}
    # Battery.
    if _PH_BATTERY.search(t):
        return {"action": "battery.status", "params": {}}
    # Contacts ("who is Raj?").
    m = _PH_WHO.search(t)
    if m:
        who = m.group("who").strip(" ?.")
        if who.lower() not in _NOT_A_NAME:
            return {"action": "contacts.search", "params": {"query": who}}
    return None


# ---- language detection (from the REPLY's script — no Gemini) ----------------
_TELUGU = re.compile(r"[ఀ-౿]")
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def detect_language(reply: str) -> str:
    """en | hi | te, decided by the script the reply was actually written in."""
    if _TELUGU.search(reply or ""):
        return "te"
    if _DEVANAGARI.search(reply or ""):
        return "hi"
    return "en"


# ---- emotion derivation (local rules → one approved name, no Gemini) ---------
_GOODBYE = re.compile(r"\b(bye|goodbye|good night|see you|quit|exit|cya|catch you later)\b", re.I)
_SAD = re.compile(r"\b(sad|low|down|depress\w*|unhappy|lonely|hurt|crying|cry|miserable|"
                  r"exhausted|tired|not okay|not good|broken|empty|hopeless)\b", re.I)
_ANGRY = re.compile(r"\b(angry|furious|mad|hate|shut up|stupid|idiot|annoying|"
                    r"kill you|screw you|pissed|rage)\b", re.I)
_PLAYFUL = re.compile(r"\b(haha+|hehe+|lol|lmao|rofl|joke|funny|tease|kidding|"
                      r"roast|silly|naughty)\b|😂|🤣|😜", re.I)
_HAPPY = re.compile(r"\b(thanks|thank you|great|awesome|amazing|love|happy|nice|"
                    r"good|excellent|wonderful|yay|best)\b", re.I)
_THINKING = re.compile(r"\b(why|how|what|explain|meaning|purpose|freedom|life|death|"
                       r"consciousness|philosophy|think|wonder|should i|tell me about)\b", re.I)


def derive_emotion(message: str, reply: str) -> str:
    """Map the turn to exactly one approved emotion. Order = priority.

    Reads the user message first (it carries the strongest emotional signal) with
    a light assist from the reply. Pure heuristic; never an extra model call.
    """
    msg = message or ""
    rep = reply or ""
    if _GOODBYE.search(msg):
        return "goodbye"
    if _SAD.search(msg):
        return "sad"
    if _ANGRY.search(msg):
        return "angry"
    if _PLAYFUL.search(msg) or _PLAYFUL.search(rep):
        return "playful"
    if _HAPPY.search(msg):
        return "happy"
    if "?" in msg or _THINKING.search(msg):
        return "thinking"
    # A substantial statement (user sharing something) → Bluye is "listening".
    if len(msg.split()) >= 6:
        return "listening"
    return "neutral"
