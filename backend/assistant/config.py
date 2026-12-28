"""
Central configuration.

All secrets come from environment variables (loaded from a .env file).
NOTHING sensitive is hard-coded here. See .env.example for the keys.
"""
import os
from dataclasses import dataclass, field
from dotenv import load_dotenv, find_dotenv

# Load the nearest .env walking up the tree (project root or bluye/ folder).
load_dotenv(find_dotenv(usecwd=True))


def _get(key: str, default: str = "") -> str:
    val = os.getenv(key, default)
    if val:
        val = val.strip()
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1].strip()
    return val if val else default


# ---------------------------------------------------------------- API keys
GOOGLE_API_KEY = _get("GOOGLE_API_KEY")
SERPAPI_KEY = _get("SERPAPI_KEY")
CALENDARIFIC_API_KEY = _get("CALENDARIFIC_API_KEY")

# ---------------------------------------------------------------- LLM
GEMINI_MODEL = _get("GEMINI_MODEL", "gemini-2.5-flash")
# Comma-separated models tried (in order) when the primary hits a 429 rate-limit.
GEMINI_FALLBACK_MODELS = [m.strip() for m in _get(
    "GEMINI_FALLBACK_MODELS", "gemini-2.5-flash-lite,gemini-flash-lite-latest"
).split(",") if m.strip()]
GEMINI_MODEL_PRIORITY = [m.strip() for m in _get(
    "GEMINI_MODEL_PRIORITY",
    "gemini-flash-lite-latest,gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-2.5-flash-lite",
).split(",") if m.strip()]
GEMINI_ENABLE_LEGACY_FALLBACK = _get("GEMINI_ENABLE_LEGACY_FALLBACK", "true").lower() == "true"
GEMINI_MAX_KEY_ATTEMPTS = int(_get("GEMINI_MAX_KEY_ATTEMPTS", "7"))
GEMINI_MAX_MODEL_FALLBACKS = int(_get("GEMINI_MAX_MODEL_FALLBACKS", "3"))
GEMINI_ENABLE_PROJECT_AWARE_ROUTING = _get("GEMINI_ENABLE_PROJECT_AWARE_ROUTING", "true").lower() == "true"
GEMINI_ENABLE_QUOTA_TRACKING = _get("GEMINI_ENABLE_QUOTA_TRACKING", "true").lower() == "true"
GEMINI_ENABLE_REQUEST_DEDUPLICATION = _get("GEMINI_ENABLE_REQUEST_DEDUPLICATION", "true").lower() == "true"
GEMINI_ENABLE_MODEL_PROBES = _get("GEMINI_ENABLE_MODEL_PROBES", "false").lower() == "true"
GEMINI_TRANSIENT_MAX_RETRIES = int(_get("GEMINI_TRANSIENT_MAX_RETRIES", "2"))
GEMINI_TRANSIENT_BACKOFF_BASE_S = float(_get("GEMINI_TRANSIENT_BACKOFF_BASE_S", "0.25"))
GEMINI_TRANSIENT_BACKOFF_MAX_S = float(_get("GEMINI_TRANSIENT_BACKOFF_MAX_S", "4.0"))
GEMINI_KEY_PROJECT_IDS = [x.strip() for x in _get("GEMINI_KEY_PROJECT_IDS", "").split(",")]
# Support up to 7 rotating Gemini API keys.
GEMINI_API_KEYS = [
    _get(f"GEMINI_API_KEY_{i}") for i in range(1, 8)
]
if not any(GEMINI_API_KEYS) and GOOGLE_API_KEY:
    GEMINI_API_KEYS = [GOOGLE_API_KEY]
GEMINI_KEY_COOLDOWN_S = float(_get("GEMINI_KEY_COOLDOWN_S", "60"))
# Autonomous Gemini Model & Discovery configuration
GEMINI_MODEL_POLICY = _get("GEMINI_MODEL_POLICY", "auto")
GEMINI_PRIMARY_MODEL = _get("GEMINI_PRIMARY_MODEL", _get("GEMINI_MODEL", "gemini-flash-lite-latest"))
# Realtime SEARCH/NO_SEARCH classifier runs before every ambiguous reply, so it
# uses a fast non-thinking model. Set REALTIME_INTENT_THINKING_BUDGET="" for
# models that reject thinking_budget=0 (e.g. gemini-3.5-flash-lite).
REALTIME_INTENT_MODEL = _get("REALTIME_INTENT_MODEL", "gemini-3.1-flash-lite")
REALTIME_INTENT_THINKING_BUDGET = _get("REALTIME_INTENT_THINKING_BUDGET", "0").strip()
# Reasoning depth for the spoken reply on Gemini 3 models (minimal/low/medium/high;
# empty = model default). "minimal" measured ~0.3 s faster median with a shorter tail.
GEMINI_CHAT_THINKING_LEVEL = _get("GEMINI_CHAT_THINKING_LEVEL", "minimal").strip().lower()
# Per-request timeout (ms) for reply generation; 0 disables.
GEMINI_CHAT_TIMEOUT_MS = int(_get("GEMINI_CHAT_TIMEOUT_MS", "12000"))
GEMINI_REGISTRY_CACHE_TTL_S = float(_get("GEMINI_REGISTRY_CACHE_TTL_S", "86400"))
GEMINI_REGISTRY_FILE = _get("GEMINI_REGISTRY_FILE", "")


def get_workload_model(env_key: str, profile: str = "BACKGROUND_TEXT", fallback: str | None = None) -> str:
    """Resolve auxiliary workload model: env override -> registry profile -> primary fallback."""
    val = _get(env_key)
    if val and val != "gemini-2.5-flash-lite":
        return val
    try:
        from assistant.llm.gemini_registry import GEMINI_REGISTRY
        return GEMINI_REGISTRY.get_model_for_profile(profile)
    except Exception:
        return fallback or GEMINI_PRIMARY_MODEL
ASSISTANT_NAME = _get("ASSISTANT_NAME", "Bluey")
# The one person Bluey treats as its bonded companion.  A shared microphone is
# not proof of identity: other people can talk through the same input channel.
PRIMARY_COMPANION_NAME = _get("PRIMARY_COMPANION_NAME", "Jagadheesh")
# Spoken clock/date context is independent of the container host timezone.
ASSISTANT_TIMEZONE = _get("ASSISTANT_TIMEZONE", "Asia/Kolkata")
# Seconds to back off after a 429 before falling through to the next model.
GEMINI_RATE_LIMIT_DELAY = float(_get("GEMINI_RATE_LIMIT_DELAY", "0.5"))
# Max number of recent history messages included in the Gemini prompt.
GEMINI_MAX_HISTORY = int(_get("GEMINI_MAX_HISTORY", "5"))
# Minimum seconds between LLM dispatches — throttles Gemini to dodge 429s.
GEMINI_MIN_DISPATCH_INTERVAL = float(_get("GEMINI_MIN_DISPATCH_INTERVAL", "1.5"))

# ---------------------------------------------------------------- STT
# faster-whisper model: tiny / base / small / medium / large-v3
STT_MODEL_SIZE = _get("STT_MODEL_SIZE", "small")
STT_FAST_MODEL_SIZE = _get("STT_FAST_MODEL_SIZE", "tiny")
# device: "cuda" (GTX 1650 ok with int8) or "cpu"
STT_DEVICE = _get("STT_DEVICE", "auto")
STT_COMPUTE_TYPE = _get("STT_COMPUTE_TYPE", "")  # "" = auto pick
STT_GPU_COMPUTE_TYPE = _get("STT_GPU_COMPUTE_TYPE", "float16")
STT_CPU_COMPUTE_TYPE = _get("STT_CPU_COMPUTE_TYPE", "int8")
STT_SAMPLE_RATE = 16000
STT_BEAM_SIZE = int(_get("STT_BEAM_SIZE", "1"))  # 1 = greedy = fastest
STT_CPU_THREADS = int(_get("STT_CPU_THREADS", "0"))  # 0 = CTranslate2 auto
STT_NUM_WORKERS = int(_get("STT_NUM_WORKERS", "1"))  # parallel CTranslate2 workers
# VAD pre-filter (skip whisper on silence) + language-detection cache.
STT_VAD_PREFILTER = _get("STT_VAD_PREFILTER", "true").lower() == "true"
STT_PREFILTER_RMS = float(_get("STT_PREFILTER_RMS", "0.005"))  # normalized-audio RMS gate
STT_LANG_CACHE_REUSE = int(_get("STT_LANG_CACHE_REUSE", "8"))
# Cache a detected language once it's at least this confident (lower than the old
# 0.75 — on CPU/short audio, clear English only scores ~0.55-0.70, so 0.75 never
# cached and every final re-paid the ~1.7s detection cost).
STT_LANG_CACHE_MIN_PROB = float(_get("STT_LANG_CACHE_MIN_PROB", "0.50"))
# Drop a FINAL that has waited longer than this in the queue (backlog) — better
# to skip a stale utterance than answer it 25s late.
STT_MAX_STALE_S = float(_get("STT_MAX_STALE_S", "8.0"))
# Reject noise hallucinations: drop finals below this language confidence, and
# unexpected languages unless very confident. User speaks te/hi/en (+ta).
STT_MIN_LANG_PROB = float(_get("STT_MIN_LANG_PROB", "0.25"))
STT_EXPECTED_LANGS = {s.strip() for s in _get("STT_EXPECTED_LANGS", "te,hi,en,ta").split(",") if s.strip()}
# Force a language ("en"/"hi"/"te") or set "auto" for multilingual detect.
_STT_LANGUAGE_RAW = _get("STT_LANGUAGE", "en").lower()
STT_LANGUAGE = None if _STT_LANGUAGE_RAW in {"", "auto"} else _STT_LANGUAGE_RAW
STT_LANGUAGE_LABEL = "auto" if STT_LANGUAGE is None else STT_LANGUAGE
# When auto-detecting, skip the costly per-partial language detection: partials
# decode as English; only final utterances run real detection.
STT_LANGUAGE_DETECT_ONLY_ON_FINAL = _get(
    "STT_LANGUAGE_DETECT_ONLY_ON_FINAL", "true").lower() == "true"
STT_PARTIAL_LANGUAGE = _get("STT_PARTIAL_LANGUAGE", "en")
STT_WARMUP_SECONDS = float(_get("STT_WARMUP_SECONDS", "0.35"))
STT_STARTUP_WAIT_SECONDS = float(_get("STT_STARTUP_WAIT_SECONDS", "90"))
STT_ENABLE_PARTIALS = _get("STT_ENABLE_PARTIALS", "true").lower() == "true"
STT_PARTIAL_INTERVAL_MS = int(_get("STT_PARTIAL_INTERVAL_MS", "500"))
STT_PARTIAL_MIN_AUDIO_MS = int(_get("STT_PARTIAL_MIN_AUDIO_MS", "700"))
STT_PROFILE_WINDOW = int(_get("STT_PROFILE_WINDOW", "10"))

# ---------------------------------------------------------------- VAD
VAD_AGGRESSIVENESS = int(_get("VAD_AGGRESSIVENESS", "2"))   # 0..3, higher = stricter
VAD_FRAME_MS = 30                                           # 10/20/30 supported
# Adaptive endpointing: a short utterance ends after VAD_SILENCE_MS of silence
# (snappy for quick questions); the longer you speak, the more silence is
# tolerated before ending (so mid-sentence thinking pauses don't cut you off),
# up to VAD_SILENCE_MAX_MS. This is what lets long sentences be heard fully.
VAD_SILENCE_MS = int(_get("VAD_SILENCE_MS", "650"))         # base end-of-turn gap
VAD_SILENCE_MAX_MS = int(_get("VAD_SILENCE_MAX_MS", "1600"))  # cap for long speech
VAD_SILENCE_GROW_MS_PER_SEC = int(_get("VAD_SILENCE_GROW_MS_PER_SEC", "180"))
VAD_MIN_UTTERANCE_MS = int(_get("VAD_MIN_UTTERANCE_MS", "250"))
VAD_MAX_UTTERANCE_MS = int(_get("VAD_MAX_UTTERANCE_MS", "30000"))  # allow long turns
SEMANTIC_ENDPOINTING = _get("SEMANTIC_ENDPOINTING", "false").lower() == "true"
SEMANTIC_ENDPOINT_MIN_MS = int(_get("SEMANTIC_ENDPOINT_MIN_MS", "900"))
SEMANTIC_ENDPOINT_SILENCE_MS = int(_get("SEMANTIC_ENDPOINT_SILENCE_MS", "240"))

# ---------------------------------------------------------------- Hybrid STT (Phase 1)
# Re-transcribe CONVERSATIONAL finals with Gemini audio for accuracy; commands
# stay on Whisper; any failure falls back to Whisper. OFF by default — each
# conversational turn costs one extra Gemini call (mind the rate limits).
HYBRID_STT = _get("HYBRID_STT", "false").lower() == "true"
HYBRID_STT_MODEL = get_workload_model("HYBRID_STT_MODEL", "LOW_LATENCY_TEXT")
HYBRID_STT_TIMEOUT_S = float(_get("HYBRID_STT_TIMEOUT_S", "45.0"))
# Gemini 3 thinking level for cloud STT ("" = model default).
HYBRID_STT_THINKING_LEVEL = _get("HYBRID_STT_THINKING_LEVEL", "minimal").strip().lower()

# ---------------------------------------------------------------- TTS
# Backend: "edge" (Edge-TTS, default) or "piper" (local, calm British BLUYE).
TTS_BACKEND = _get("TTS_BACKEND", "edge")
# Path to a Piper .onnx voice (e.g. en_GB-alan-medium.onnx); its .json sits beside it.
PIPER_MODEL_PATH = _get("PIPER_MODEL_PATH", "")
# Per-language Edge-TTS voices. Romanised/code-switched text falls back to EN.
VOICE_MAP = {
    "en": _get("TTS_VOICE_EN", "en-GB-ThomasNeural"),   # softer British (Edge fallback)
    "hi": _get("TTS_VOICE_HI", "hi-IN-MadhurNeural"),
    "te": _get("TTS_VOICE_TE", "te-IN-MohanNeural"),
    "ta": _get("TTS_VOICE_TA", "ta-IN-PallaviNeural"),  # Tamil (user speaks ta too)
}
DEFAULT_VOICE = VOICE_MAP["en"]
# Optional per-language tone (Edge rate/pitch). Empty = use the default
# emotion-based style, i.e. no special per-language override.
TTS_TE_RATE = _get("TTS_TE_RATE", "")
TTS_TE_PITCH = _get("TTS_TE_PITCH", "")
TTS_HI_RATE = _get("TTS_HI_RATE", "")
TTS_HI_PITCH = _get("TTS_HI_PITCH", "")

# ---------------------------------------------------------------- Barge-in
# Words that always interrupt speech, regardless of echo.
INTERRUPT_WORDS = {"stop", "cancel", "wait", "enough", "quiet", "halt", "shush",
                   "ruko", "aap ruk", "aagu", "aapu", ASSISTANT_NAME.lower()}
# If True, ONLY interrupt-words can barge-in while speaking (robust against
# the mic picking up the assistant's own voice / echo). If False, any
# confident user utterance barges in. Set True if you hear self-triggering.
BARGE_IN_KEYWORDS_ONLY = _get("BARGE_IN_KEYWORDS_ONLY", "true").lower() == "true"

# Full-duplex (listen while speaking). Best with headphones or hardware echo
# cancellation; ENABLE_AEC adds a software guard for normal speakers.
FULL_DUPLEX = _get("FULL_DUPLEX", "false").lower() == "true"
# Optional acoustic echo-control hook. If a WebRTC/Speex APM binding is not
# installed, Bluye falls back to a conservative echo suppressor while speaking.
ENABLE_AEC = _get("ENABLE_AEC", "true").lower() == "true"
# How long to keep ignoring the mic after speech ends (echo tail), milliseconds.
SPEECH_TAIL_GUARD_MS = int(_get("SPEECH_TAIL_GUARD_MS", "400"))

# ---------------------------------------------------------------- Mobile GPS
# The phone streams live GPS over /ws/mobile. GET /api/mobile/location reports
# connected=False when no frame has arrived for this many seconds. The mobile app
# sends a heartbeat every ~5s even while stationary, so a generous window here
# keeps a still phone "connected" without hiding a genuinely dead stream.
MOBILE_GPS_TIMEOUT_SECONDS = float(_get("MOBILE_GPS_TIMEOUT_SECONDS", "20"))

# ---------------------------------------------------------------- Files
DATA_DIR = _get("DATA_DIR", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not GEMINI_REGISTRY_FILE:
    GEMINI_REGISTRY_FILE = os.path.join(DATA_DIR, "gemini_model_registry.json")
NAME_FILE = os.path.join(DATA_DIR, "user_name.txt")
MEMORY_FILE = os.path.join(DATA_DIR, "memory.json")
CONVERSATION_HISTORY_FILE = os.path.join(DATA_DIR, "conversation_history.json")
HISTORY_TURNS = int(_get("HISTORY_TURNS", "8"))
SESSION_SUMMARY_FILE = os.path.join(DATA_DIR, "session_summary.json")
VECTOR_MEMORY_FILE = os.path.join(DATA_DIR, "vector_memory.json")
MOOD_FILE = os.path.join(DATA_DIR, "mood_state.json")  # Phase 7: emotional continuity
# performance_log.json is pure instrumentation — cap it so it never bloats memory/disk.
# ~16 serialized lines per record, so 300 records ≈ 4.8k lines, safely under 5k.
PERF_LOG_MAX_LINES = int(_get("PERF_LOG_MAX_LINES", "5000"))
PERF_LOG_LINES_PER_RECORD = int(_get("PERF_LOG_LINES_PER_RECORD", "16"))
MEMORY_TOP_K = int(_get("MEMORY_TOP_K", "5"))
# Minimum cosine similarity for a retrieved memory to be injected. Balanced so
# relevant memories surface naturally but an off-topic past chat doesn't hijack a
# reply. When the user explicitly asks to recall, the lower RECALL threshold is
# used so Bluye can actually remember.
MEMORY_MIN_SIMILARITY = float(_get("MEMORY_MIN_SIMILARITY", "0.30"))
MEMORY_RECALL_MIN_SIMILARITY = float(_get("MEMORY_RECALL_MIN_SIMILARITY", "0.05"))
SUMMARY_EVERY_TURNS = int(_get("SUMMARY_EVERY_TURNS", "10"))

# ------------------------------------------------- Long-term memory v2 (engine)
# All new memory state lives under this folder (working/profile/projects/
# episodes/emotions/relationship JSON + the semantic index .npy/.meta.json).
MEMORY_DIR = _get("MEMORY_DIR", os.path.join(DATA_DIR, "memory_store"))
# Embedding backend: auto | sentence-transformers | hash.
#   auto  → sentence-transformers (local, free) → hash (offline fallback).
# Memory embeddings are LOCAL-only by design — Gemini is used for conversation
# generation only, never for embeddings (no network/API cost per memory op).
# On a RAM-constrained Pi, set MEMORY_EMBED_BACKEND=hash to skip the model load.
MEMORY_EMBED_BACKEND = _get("MEMORY_EMBED_BACKEND", "auto")
MEMORY_EMBED_MODEL_ST = _get("MEMORY_EMBED_MODEL_ST", "all-MiniLM-L6-v2")
# Layer 1: working-memory turns kept (always injected). Tip: also raise
# GEMINI_MAX_HISTORY in .env to widen the verbatim recent-turn window.
MEMORY_WORKING_TURNS = int(_get("MEMORY_WORKING_TURNS", "24"))
# The working-memory "current topic" is a consolidation summary refreshed only
# every ~20 turns. Without decay it lingers and bleeds a stale subject (e.g. an
# old "gym" chat) into every later unrelated turn. Stop injecting it once it is
# older than this many seconds (0 = never expire).
MEMORY_TOPIC_TTL_S = float(_get("MEMORY_TOPIC_TTL_S", "600"))
# Consolidation (LLM extraction) cadence and importance gate.
MEMORY_CONSOLIDATE_EVERY = int(_get("MEMORY_CONSOLIDATE_EVERY", "20"))
MEMORY_IMPORTANCE_THRESHOLD = int(_get("MEMORY_IMPORTANCE_THRESHOLD", "6"))
MEMORY_RETRIEVAL_TOP_K = int(_get("MEMORY_RETRIEVAL_TOP_K", "6"))
MEMORY_CONTEXT_MAX_CHARS = int(_get("MEMORY_CONTEXT_MAX_CHARS", "2600"))
MEMORY_VECTOR_MAX_ENTRIES = int(_get("MEMORY_VECTOR_MAX_ENTRIES", "5000"))
# LLM-based extraction/consolidation (small/fast model — never the turn model).
MEMORY_EXTRACTION = _get("MEMORY_EXTRACTION", "true").lower() == "true"
MEMORY_EXTRACTION_MODEL = get_workload_model("MEMORY_EXTRACTION_MODEL", "BACKGROUND_TEXT")

# ---------------------------------------------------------------- Natural voice
ENABLE_FILLERS = _get("ENABLE_FILLERS", "false").lower() == "true"  # legacy emotion fillers
# Phase 3: occasional, rate-limited human lead-ins on Bluye's own replies.
ENABLE_HUMANIZER = _get("ENABLE_HUMANIZER", "true").lower() == "true"
STREAM_MIN_WORDS = int(_get("STREAM_MIN_WORDS", "7"))
STREAM_MAX_WORDS = int(_get("STREAM_MAX_WORDS", "18"))

# ---------------------------------------------------------------- Backchannel
# Dynamic, LLM-generated "listening" sounds ("hmm"/"yeah"/"I see") played while
# the USER is still speaking. A separate fast model — never the main turn LLM.
ENABLE_BACKCHANNEL = _get("ENABLE_BACKCHANNEL", "true").lower() == "true"
BACKCHANNEL_MODEL = get_workload_model("BACKCHANNEL_MODEL", "LOW_LATENCY_TEXT")
BACKCHANNEL_VOLUME = float(_get("BACKCHANNEL_VOLUME", "0.7"))     # 0..1 softer than speech
BACKCHANNEL_MIN_GAP_S = float(_get("BACKCHANNEL_MIN_GAP_S", "4.0"))
BACKCHANNEL_MAX_PER_TURN = int(_get("BACKCHANNEL_MAX_PER_TURN", "3"))
BACKCHANNEL_MIN_WORDS = int(_get("BACKCHANNEL_MIN_WORDS", "8"))
BACKCHANNEL_PAUSE_MS = int(_get("BACKCHANNEL_PAUSE_MS", "800"))   # mid-speech pause trigger
BACKCHANNEL_LLM_TIMEOUT_S = float(_get("BACKCHANNEL_LLM_TIMEOUT_S", "0.5"))
# Phase 4: after the user has spoken this long in one utterance, drop a brief
# "I'm listening, sir" / "go on" acknowledgment.
BACKCHANNEL_LONG_SPEECH_MS = int(_get("BACKCHANNEL_LONG_SPEECH_MS", "10000"))

# ----------------------------------------------- Real-time knowledge layer
# Additive layer: when a query needs *current* internet data (news/today/latest/
# stock/weather/sports/…), Bluye searches the web, extracts the top articles and
# injects a sanitised briefing into the Gemini prompt so it answers in its own
# voice. Definitional/timeless queries ("what is Python") never search.
REALTIME_ENABLED = _get("REALTIME_ENABLED", "true").lower() == "true"
# Search backend: auto (SerpAPI → DuckDuckGo fallback) | serpapi | duckduckgo.
REALTIME_PROVIDER = _get("REALTIME_PROVIDER", "auto").lower()
REALTIME_MAX_RESULTS = int(_get("REALTIME_MAX_RESULTS", "5"))
REALTIME_GL = _get("REALTIME_GL", "IN")   # SerpAPI geo (country)
REALTIME_HL = _get("REALTIME_HL", "en")   # SerpAPI host language
# Article extraction (readability-lxml / trafilatura; bs4 helper only).
REALTIME_EXTRACT = _get("REALTIME_EXTRACT", "false").lower() == "true"
REALTIME_MAX_EXTRACT_ARTICLES = int(_get("REALTIME_MAX_EXTRACT_ARTICLES", "3"))
REALTIME_FETCH_TIMEOUT_S = float(_get("REALTIME_FETCH_TIMEOUT_S", "5.0"))
REALTIME_EXTRACT_MAX_CHARS = int(_get("REALTIME_EXTRACT_MAX_CHARS", "1200"))
REALTIME_CONTEXT_MAX_CHARS = int(_get("REALTIME_CONTEXT_MAX_CHARS", "3500"))
# Optional pre-summarisation pass on a small/fast model (extra LLM call — OFF by
# default to protect rate limits; Gemini already summarises the injected context).
REALTIME_SUMMARIZE = _get("REALTIME_SUMMARIZE", "false").lower() == "true"
REALTIME_SUMMARIZER_MODEL = get_workload_model("REALTIME_SUMMARIZER_MODEL", "BACKGROUND_TEXT")
REALTIME_SUMMARIZER_TIMEOUT_S = float(_get("REALTIME_SUMMARIZER_TIMEOUT_S", "6.0"))
# Disk cache of fetched context, keyed by query hash. TTL per query class.
REALTIME_CACHE_DIR = _get("REALTIME_CACHE_DIR", os.path.join(DATA_DIR, "cache"))
REALTIME_TTL_NEWS_S = int(_get("REALTIME_TTL_NEWS_S", "1800"))       # news   = 30 min
REALTIME_TTL_WEATHER_S = int(_get("REALTIME_TTL_WEATHER_S", "900"))  # weather= 15 min
REALTIME_TTL_GENERAL_S = int(_get("REALTIME_TTL_GENERAL_S", "43200"))  # general= 12 h

# ----------------------------------------------- Desktop Tools Layer (V2)
# Additive: app/file/browser tools dispatched through a single ToolExecutor,
# selected by Gemini tool-calling. Fully backward-compatible — set
# TOOLS_ENABLED=false to disable the whole layer and behave exactly as before.
TOOLS_ENABLED = _get("TOOLS_ENABLED", "true").lower() == "true"
# Per-tool execution timeout (seconds) enforced by the ToolExecutor.
TOOLS_TIMEOUT_S = float(_get("TOOLS_TIMEOUT_S", "25.0"))
# Structured audit log of every tool call (Phase 7).
TOOLS_LOG_FILE = _get("TOOLS_LOG_FILE", os.path.join(DATA_DIR, "logs", "tools.log"))
# Use Gemini to SELECT a tool + fill args (Phase 5). When false, only the fast
# deterministic intent matcher runs (no extra LLM call).
TOOLS_GEMINI_SELECTION = _get("TOOLS_GEMINI_SELECTION", "true").lower() == "true"
# Small/fast model for tool selection — never the main turn model.
TOOLS_SELECTION_MODEL = get_workload_model("TOOLS_SELECTION_MODEL", "STRUCTURED_JSON")
TOOLS_SELECTION_TIMEOUT_S = float(_get("TOOLS_SELECTION_TIMEOUT_S", "4.0"))
# After a tool runs, ask Gemini to phrase the spoken reply in Bluye's voice.
# When false (or on any failure) the tool's own message is spoken directly.
TOOLS_NATURAL_RESPONSE = _get("TOOLS_NATURAL_RESPONSE", "true").lower() == "true"
TOOLS_RESPONSE_MODEL = get_workload_model("TOOLS_RESPONSE_MODEL", "STRUCTURED_JSON")
TOOLS_RESPONSE_TIMEOUT_S = float(_get("TOOLS_RESPONSE_TIMEOUT_S", "3.0"))

# ---- Browser tools (Playwright) ----
TOOLS_BROWSER_HEADLESS = _get("TOOLS_BROWSER_HEADLESS", "true").lower() == "true"
TOOLS_BROWSER_TIMEOUT_S = float(_get("TOOLS_BROWSER_TIMEOUT_S", "20.0"))
TOOLS_BROWSER_MAX_CHARS = int(_get("TOOLS_BROWSER_MAX_CHARS", "1200"))

# ---- File tools (read-only) ----
# Comma-separated roots the read-only file tools may search. Defaults to the
# user's home folder + its common subfolders. Nothing outside these is touched.
_DEFAULT_FILE_ROOTS = ",".join([
    os.path.expanduser("~"),
])
TOOLS_FILE_ROOTS = [r.strip() for r in _get("TOOLS_FILE_ROOTS", _DEFAULT_FILE_ROOTS).split(",")
                    if r.strip()]

# ----------------------------------------------- Reliability / Health (V2)
# Additive resilience layer: a HealthMonitor thread heartbeats every service and
# auto-restarts any that die, so no single exception can take Bluye down. All
# toggles default to safe values; set HEALTH_MONITOR_ENABLED=false to behave
# exactly as before (services still run, just without supervision).
HEALTH_MONITOR_ENABLED = _get("HEALTH_MONITOR_ENABLED", "true").lower() == "true"
HEALTH_INTERVAL_S = float(_get("HEALTH_INTERVAL_S", "15"))      # heartbeat cadence
HEALTH_AUTO_RECOVERY = _get("HEALTH_AUTO_RECOVERY", "true").lower() == "true"
# Cap automatic restarts per service so a permanently-broken dependency (e.g. no
# mic, no model) can't spin in a tight restart loop. Counter is per service.
HEALTH_MAX_RESTARTS = int(_get("HEALTH_MAX_RESTARTS", "5"))
# Seconds to wait after a restart before counting the service healthy again.
HEALTH_RESTART_BACKOFF_S = float(_get("HEALTH_RESTART_BACKOFF_S", "2.0"))
# Log a [HEALTH] heartbeat EVERY cycle. Default false → the monitor is silent in
# steady state and only logs on a state change or an actual failure (zero log I/O
# while healthy). Set true for verbose per-cycle heartbeats.
HEALTH_LOG_HEARTBEAT = _get("HEALTH_LOG_HEARTBEAT", "false").lower() == "true"

# ----------------------------------------------- Navigation destination resolver (V2)
# AI-assisted destination resolution: an LLM normalises a messy spoken place name
# ("Golkonda") into a canonical, geocodable string ("Golconda Fort Hyderabad
# Telangana India") BEFORE the geocoder runs, so ambiguous names stop resolving to
# the wrong city. Below the confidence threshold (or on any LLM failure) navigation
# falls back to the raw geocoder + manual alias table — never worse than before.
# Set DEST_RESOLVER_ENABLED=false to disable the layer and behave exactly as before.
DEST_RESOLVER_ENABLED = _get("DEST_RESOLVER_ENABLED", "true").lower() == "true"
# Small/fast model — this is a short normalisation call, never the main turn model.
DEST_RESOLVER_MODEL = get_workload_model("DEST_RESOLVER_MODEL", "LOW_LATENCY_TEXT")
# Minimum confidence to trust the LLM's canonical name; otherwise fall back.
DEST_RESOLVER_MIN_CONFIDENCE = float(_get("DEST_RESOLVER_MIN_CONFIDENCE", "0.55"))
DEST_RESOLVER_TIMEOUT_S = float(_get("DEST_RESOLVER_TIMEOUT_S", "5.0"))
# Region assumed when the spoken text doesn't name a city (matches the rider's home).
DEST_RESOLVER_REGION_HINT = _get(
    "DEST_RESOLVER_REGION_HINT", "Hyderabad, Telangana, India")

# Map matching (road snapping): snap the raw GPS fix onto the road network via the
# OpenRouteService Snap API before the route is calculated, so the route origin
# sits on the road where the rider is instead of leaving a gap. Best-effort — a
# missing key, network error, or a snap farther than MAP_MATCH_MAX_SNAP_M all fall
# back to the raw fix. Set MAP_MATCH_ENABLED=false to route straight from raw GPS.
# Default false for production latency: Directions already snaps the route onto
# roads, while a separate Snap call adds ~0.6-1.2s and occasionally multi-second
# outliers before every route.
MAP_MATCH_ENABLED = _get("MAP_MATCH_ENABLED", "false").lower() == "true"
# Reject (ignore) a snapped point farther than this from the raw fix — it almost
# certainly landed on the wrong road; a small gap beats a wrong start.
MAP_MATCH_MAX_SNAP_M = float(_get("MAP_MATCH_MAX_SNAP_M", "50"))
# Search radius handed to the Snap API for the nearest road.
MAP_MATCH_RADIUS_M = float(_get("MAP_MATCH_RADIUS_M", "350"))
MAP_MATCH_TIMEOUT_S = float(_get("MAP_MATCH_TIMEOUT_S", "8.0"))

# ----------------------------------------------- Place search + ranking (V3)
# Ambiguous destinations ("Tank Bund", "Airport", "Railway Station") exist in many
# cities, so a single top geocoder hit often picks the wrong one. Place search asks
# Nominatim for several candidates and ranks them against the rider — by whether
# they sit in the rider's current city, how far they are, and OSM importance — then
# auto-picks the best. With no usable candidate it falls back to the direct
# geocoder. Set PLACE_SEARCH_ENABLED=false to behave exactly like V2.
PLACE_SEARCH_ENABLED = _get("PLACE_SEARCH_ENABLED", "true").lower() == "true"
PLACE_SEARCH_LIMIT = int(_get("PLACE_SEARCH_LIMIT", "5"))
# Ranking weights (a candidate's score is the weighted sum of these signals, each
# normalised to 0..1). City match dominates so a "Tank Bund" in the rider's city
# beats a more "important" one elsewhere; distance breaks the rest; importance
# settles ties between nearby same-city candidates.
PLACE_SEARCH_W_CITY = float(_get("PLACE_SEARCH_W_CITY", "0.5"))
PLACE_SEARCH_W_DISTANCE = float(_get("PLACE_SEARCH_W_DISTANCE", "0.3"))
PLACE_SEARCH_W_IMPORTANCE = float(_get("PLACE_SEARCH_W_IMPORTANCE", "0.2"))
# Distance decay scale (km): the distance score is 1/(1 + dist_km/scale), so a
# faraway-but-valid destination (airport) still scores, just below a close one.
PLACE_SEARCH_DIST_SCALE_KM = float(_get("PLACE_SEARCH_DIST_SCALE_KM", "15"))
# If even the best candidate scores below this, treat it as "no good candidate"
# and fall back to the direct geocoder. 0 = accept any candidate the search found.
PLACE_SEARCH_MIN_SCORE = float(_get("PLACE_SEARCH_MIN_SCORE", "0"))
# V4 category-match weight (query "Airport" -> prefer an aeroway candidate).
PLACE_SEARCH_W_CATEGORY = float(_get("PLACE_SEARCH_W_CATEGORY", "0.15"))
# V5 agentic ranking signals. Kept small so existing city/proximity behaviour is
# preserved, while repeated choices and close name matches can break ties.
PLACE_SEARCH_W_NAME = float(_get("PLACE_SEARCH_W_NAME", "0.15"))
PLACE_SEARCH_W_HISTORY = float(_get("PLACE_SEARCH_W_HISTORY", "0.2"))
# Nearby Search Agent: expand only when a tighter local search finds nothing.
PLACE_SEARCH_RADII_KM = [
    float(x.strip())
    for x in _get("PLACE_SEARCH_RADII_KM", "5,10,25").split(",")
    if x.strip()
]
PLACE_SEARCH_CONFIDENCE_THRESHOLD = float(_get("PLACE_SEARCH_CONFIDENCE_THRESHOLD", "0.90"))
PLACE_SEARCH_CLARIFY_MARGIN = float(_get("PLACE_SEARCH_CLARIFY_MARGIN", "0.0"))
# Proximity guard (STEP 5): if ANY candidate is within NEAR_KM of the rider, drop
# candidates beyond FAR_KM from contention — never pick a place hundreds of km away
# when an equivalent one sits nearby.
PLACE_SEARCH_NEAR_KM = float(_get("PLACE_SEARCH_NEAR_KM", "25"))
PLACE_SEARCH_FAR_KM = float(_get("PLACE_SEARCH_FAR_KM", "150"))

# ----------------------------------------------- Rider location context (V4)
# Reverse-geocode the rider's fix into city/state/country ONCE and reuse it until
# the rider moves more than this many metres — feeds the context-aware resolver.
LOCATION_CONTEXT_CACHE_M = float(_get("LOCATION_CONTEXT_CACHE_M", "1000"))

# ----------------------------------------------- Personal places (V4)
# Saved Home / Office / Gym / Favourite Cafe. "Take me home" routes straight to the
# stored coordinates — no Gemini, no place search. JSON file, backend-owned.
PERSONAL_PLACES_FILE = _get(
    "PERSONAL_PLACES_FILE", os.path.join(DATA_DIR, "personal_places.json"))
NAVIGATION_HISTORY_FILE = _get(
    "NAVIGATION_HISTORY_FILE", os.path.join(DATA_DIR, "navigation_history.json"))
# Learned routines (Bluye V2 background intelligence): "I go to the gym at 5:30".
ROUTINES_FILE = _get("ROUTINES_FILE", os.path.join(DATA_DIR, "routines.json"))
# Companion Reminder Worker: speaks a natural nudge (via the existing TTS path)
# when it's time to leave for a routine. NO external notifications; only speaks
# while Bluye is running AND a frontend is connected.
REMINDER_ENABLED = _get("REMINDER_ENABLED", "true").lower() == "true"
REMINDER_CHECK_INTERVAL_S = float(_get("REMINDER_CHECK_INTERVAL_S", "30"))
REMINDER_BUFFER_MIN = float(_get("REMINDER_BUFFER_MIN", "10"))
# How long after the ideal reminder moment we may still speak it (e.g. Bluye was
# busy or the app opened late). Beyond this window the reminder is skipped.
REMINDER_WINDOW_MIN = float(_get("REMINDER_WINDOW_MIN", "20"))
# Fallback travel time when it can't be computed (no saved place / no GPS / ORS
# down). 0 = just use the buffer.
REMINDER_DEFAULT_TRAVEL_MIN = float(_get("REMINDER_DEFAULT_TRAVEL_MIN", "0"))
# Only compute (blocking) travel time once a routine is within this lead window,
# so we never call the router all day long.
REMINDER_MAX_LEAD_MIN = float(_get("REMINDER_MAX_LEAD_MIN", "150"))
NAVIGATION_HISTORY_MAX_PLACES = int(_get("NAVIGATION_HISTORY_MAX_PLACES", "200"))
NAVIGATION_HISTORY_VISITS_FOR_MAX_SCORE = int(_get("NAVIGATION_HISTORY_VISITS_FOR_MAX_SCORE", "20"))
NAVIGATION_MONITOR_ENABLED = _get("NAVIGATION_MONITOR_ENABLED", "true").lower() == "true"
NAVIGATION_MONITOR_INTERVAL_S = float(_get("NAVIGATION_MONITOR_INTERVAL_S", "2"))
NAVIGATION_OFF_ROUTE_M = float(_get("NAVIGATION_OFF_ROUTE_M", "55"))
NAVIGATION_REROUTE_M = float(_get("NAVIGATION_REROUTE_M", "90"))
NAVIGATION_REROUTE_COOLDOWN_S = float(_get("NAVIGATION_REROUTE_COOLDOWN_S", "12"))
NAVIGATION_ARRIVAL_RADIUS_M = float(_get("NAVIGATION_ARRIVAL_RADIUS_M", "35"))

# ---------------------------------------------------------------- Misc
SLEEP_AFTER_FAILURES = int(_get("SLEEP_AFTER_FAILURES", "5"))


@dataclass
class RuntimeFlags:
    """Mutable flags shared across services."""
    demo_mode: bool = field(default=_get("DEMO_MODE", "false").lower() == "true")


FLAGS = RuntimeFlags()
