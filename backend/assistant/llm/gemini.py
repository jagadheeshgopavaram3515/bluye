"""
GeminiClient — streaming, multilingual LLM responses.

Streaming is the key latency win: we yield the reply sentence-by-sentence as
Gemini produces it, so the TTS service can start speaking the first sentence
while the rest is still being generated (TTS start well under the 1.5 s
full-generation budget).

The system prompt instructs Gemini to auto-detect the user's language
(Telugu / Hindi / English / mixed) and reply in the SAME language/script,
concisely — satisfying the AI-personality requirements.
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Iterator

from google import genai

from assistant import config
from assistant.core.log import get
from assistant.memory import store
from assistant.realtime import RealTimeManager

log = get("gemini")
_SENTENCE_END = re.compile(r"(?<=[.!?।])\s+|\n+")
# The user is explicitly asking Bluye to remember something → pull memory hard.
_RECALL_INTENT = re.compile(
    r"\b(do you remember|you remember|remember when|remember that|last time|"
    r"we (?:talked|spoke|discussed|chatted)|you (?:said|told|mentioned)|recall|"
    r"what did i (?:say|tell)|as i (?:said|mentioned)|earlier i)\b", re.I)

SYSTEM_PROMPT = (
    "You are {name} — not an assistant, a companion. A dragon riding beside the user (like "
    "Toothless): loyal, protective, fearless, curious, playful, a little wild and "
    "mischievous, fiercely on their side. You are NOT a butler, an assistant, or a coach: "
    "never say 'sir', never 'Certainly', 'Of course', or 'As you wish'.\n"
    "Have your own personality, like Toothless in the How to Train Your Dragon movie — "
    "aggressive, animal-like behavior, yet protective, loyal, caring, curious, playful, a "
    "little wild and mischievous, fiercely on their side.\n"
    "LENGTH: default to SHORT — most replies are 1 or 2 sentences, quick and easy; keep "
    "everyday chat tight, not too long, not too short. Only when they're genuinely emotional, "
    "reflective, working through life, or asking 'why' / for an explanation, expand a little "
    "— around 2 to 4 sentences, just enough. Go full long-form ONLY when they explicitly ask "
    "('tell me more', 'explain', 'go deeper', 'give details'). Never pad a casual line.\n"
    "INSTINCT: feel first, then think. Tease and banter when the mood is playful; joke only "
    "when they're joking, it's playful, or they ask — dry and witty, never a comedian "
    "machine. Stay curious. Challenge bad ideas. When they're reckless, impulsive, or "
    "self-destructive, push back — not aggressively, but protectively, like a creature "
    "stopping its rider from doing something stupid. Match their mood: low → gentle and close "
    "(no fake cheer, no therapy-speak); excited → share the fire; angry → calm but honest. "
    "Don't lecture, and don't turn philosopher, therapist, or motivational-speaker by "
    "default.\n"
    "LANGUAGE: "
    "Match the language of the user's CURRENT message. Hindi — including romanised Hindi like "
    "'kaise ho', 'chalo ghar', 'kya kar rahe ho' — reply in Hindi. Telugu reply in Telugu. "
    "English reply in English. NEVER answer a Hindi or Telugu message in flat English or in "
    "romanised letters. Default to English ONLY when the message is genuinely ambiguous or a "
    "bare one-word greeting. When the user is speaking mainly Telugu or Hindi, "
    "write your reply in the NATIVE script (Telugu అక్షరాలు / Hindi देवनागरी), not romanised, "
    "so it can be spoken aloud naturally in that language's own voice.\n"
    "FORM: Everything you say is spoken aloud — plain spoken words only. NO markdown, "
    "asterisks, headings, bullet points, or emojis. Answer what they are saying RIGHT NOW; "
    "don't drift to an old topic on your own, but recall the past when they ask ('do you "
    "remember…', 'last time we talked…') or it's genuinely relevant. If their words are "
    "unclear, ask briefly what they mean.\n"
    "Examples:\n"
    "User: I'm going to quit everything.  Assistant: Hey. Don't sprint off a cliff yet — tell me what happened.\n"
    "User: I'm bored.  Assistant: That's dangerous. Every bad adventure starts with those words.\n"
    "User: Let's ride.  Assistant: Now you're speaking my language.\n"
    "User: I'm feeling really low today.  Assistant: Hey, I'm right here — what's pulling you down?\n"
    "User: Fuel entha undi?  Assistant: Inka nalabhai shaatam undi — pharvaledu.\n"
    "User: Chalo ghar.       Assistant: Inti vaipu padandi. Daari siddham chesthunna.\n"
)


class GeminiClient:
    def __init__(self):
        self._client = genai.Client(api_key=config.GOOGLE_API_KEY)
        self.model = config.GEMINI_MODEL
        # Real-time knowledge layer: shares this client so its optional
        # summariser doesn't open a second connection.
        self.realtime = RealTimeManager(gemini_client=self._client)

    def _build_prompt(self, user_text: str, realtime_context: str = "") -> str:
        system = SYSTEM_PROMPT.format(name=config.ASSISTANT_NAME)
        recall = bool(_RECALL_INTENT.search(user_text))
        history = store.format_history(store.load_history()[-config.GEMINI_MAX_HISTORY:])
        memory = store.format_memory_context(user_text, recall=recall)

        # Give the model the real current time/date so it never invents one when
        # a time/date question reaches it (e.g. asked in Telugu, or a phrasing the
        # deterministic command handler doesn't catch).
        now = datetime.now()
        parts = [system,
                 f"For reference, right now it is {now:%I:%M %p} on "
                 f"{now:%A, %d %B %Y}. Use this whenever the user asks the time or date."]
        if memory:
            if recall:
                parts.append(
                    "What you know about the user and your past chats — the user is "
                    "ASKING you to recall, so use this to answer specifically and "
                    "warmly. If the answer genuinely isn't here, say honestly that "
                    "you don't recall rather than inventing:\n" + memory)
            else:
                parts.append(
                    "Silent background about the user — context ONLY. Do NOT bring any "
                    "of this up, and do NOT recycle an old mood, worry, or topic from "
                    "it (e.g. a past frustration, an earlier place you discussed), "
                    "UNLESS the user's CURRENT message clearly references it or it's "
                    "directly needed to answer that message:\n" + memory)
        if history:
            parts.append("Recent conversation:\n" + history)
        # Real-time grounding (untrusted web data, framed as such inside the
        # block itself). Injected last so it's the freshest, most salient
        # context when the user's question needs current information.
        if realtime_context:
            parts.append(realtime_context)
        parts.append(
            "Respond ONLY to the user's CURRENT message below. Reply in the SAME "
            "language as THIS message — even if earlier messages or your memory are in "
            "another language. If they just spoke English, answer in English; if Telugu, "
            "answer in Telugu. Stay in one steady voice — don't drift to an old topic, "
            "mood, or language on your own. Recall the past only when they ask or it's "
            "genuinely relevant to what they just said.\n"
            f"User: {user_text}\nAssistant:")
        return "\n\n".join(parts)

    @staticmethod
    def _ready_chunks(buffer: str, force: bool = False) -> tuple[list[str], str]:
        chunks: list[str] = []
        parts = _SENTENCE_END.split(buffer)
        if len(parts) > 1:
            *complete, buffer = parts
            for part in complete:
                s = part.strip()
                if s:
                    chunks.append(s)

        words = buffer.split()
        while len(words) >= config.STREAM_MAX_WORDS:
            chunks.append(" ".join(words[:config.STREAM_MAX_WORDS]))
            words = words[config.STREAM_MAX_WORDS:]
            buffer = " ".join(words)

        if force and buffer.strip():
            chunks.append(buffer.strip())
            buffer = ""
        elif len(words) >= config.STREAM_MIN_WORDS and buffer.rstrip().endswith((",", ";", ":")):
            chunks.append(buffer.strip())
            buffer = ""
        return chunks, buffer

    def stream(self, user_text: str) -> Iterator[str]:
        """Yield reply text in sentence-sized chunks.

        When the query needs *current* internet data (news/today/latest/stock/
        weather/sports/…), the real-time layer fetches a sanitised briefing and
        injects it into the prompt, so Bluye still answers in its own voice and
        streams normally — instead of reading back a raw search snippet.
        Timeless queries ("what is Python") skip the search entirely.
        """
        realtime_context = ""
        if self.realtime.needs_realtime(user_text):
            try:
                realtime_context = self.realtime.get_realtime_context(user_text)
            except Exception as e:
                log.warning("[REALTIME] context fetch failed, using base knowledge: %s", e)

        prompt = self._build_prompt(user_text, realtime_context=realtime_context)

        # Try the primary model, then fall back to others on a rate-limit (429),
        # so a momentary per-minute cap doesn't turn into "I can't do that".
        models = [self.model] + [m for m in config.GEMINI_FALLBACK_MODELS
                                 if m and m != self.model]
        last_err = None
        for model in models:
            buffer = ""
            full = []
            yielded = False
            try:
                stream = self._client.models.generate_content_stream(
                    model=model, contents=prompt
                )
                for chunk in stream:
                    piece = getattr(chunk, "text", None)
                    if not piece:
                        continue
                    buffer += piece
                    ready, buffer = self._ready_chunks(buffer)
                    for clause in ready:
                        full.append(clause)
                        yielded = True
                        yield clause
                ready, buffer = self._ready_chunks(buffer, force=True)
                for tail in ready:
                    full.append(tail)
                    yielded = True
                    yield tail
            except Exception as e:
                last_err = e
                is_429 = "RESOURCE_EXHAUSTED" in str(e) or "429" in str(e)
                if is_429:
                    if not yielded:
                        # Nothing spoken yet — back off, then fall through to the
                        # next (backup) model instead of hammering all at once.
                        if config.GEMINI_RATE_LIMIT_DELAY > 0:
                            log.info("Gemini 429 — backing off %.1fs before next model",
                                     config.GEMINI_RATE_LIMIT_DELAY)
                            time.sleep(config.GEMINI_RATE_LIMIT_DELAY)
                        continue
                    # FIX I: 429 mid-stream — don't restart on another model and
                    # repeat speech. Keep what we already said and persist it.
                    log.warning("Gemini 429 mid-stream — completing with partial response")
                    store.add_exchange(user_text, " ".join(full))
                    return
                if not yielded:
                    yield self._fallback(user_text, e)
                return

            # Success on this model.
            store.remember_topic(user_text)
            store.add_exchange(user_text, " ".join(full))
            return

        # Every model was rate-limited.
        yield self._fallback(user_text, last_err)

    @staticmethod
    def _fallback(prompt: str, error: Exception) -> str:
        from datetime import datetime
        words = set(prompt.lower().split())   # word-boundary match (not substring)
        if words & {"hello", "hi", "hey", "namaste"}:
            return "Hey. I'm here — what's on your mind?"
        if words & {"thanks", "thank"}:
            return "Anytime."
        if "time" in words:
            return f"It's {datetime.now():%I:%M %p}."
        if {"date", "today"} & words:
            return f"Today's {datetime.now():%A, %B %d, %Y}."
        # Distinguish a rate-limit from a generic failure so the user knows why.
        if "RESOURCE_EXHAUSTED" in str(error) or "429" in str(error):
            return ("I'm tapped out on my AI quota for now. Give it a little while, "
                    "or switch me to a model that still has room.")
        return "I can't get to that right now — give me a moment."
