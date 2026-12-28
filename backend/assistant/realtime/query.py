"""Deterministic search intent; original transcript and title words stay intact."""
from __future__ import annotations
from dataclasses import dataclass, asdict, replace
from datetime import datetime
import json
import re
import unicodedata

MOVIE = re.compile(r"\b(?:movies?|films?|cinema\w*|box\s*office|public talk)\b|సినిమా|చిత్రం|फिल्म|फ़िल्म", re.I)
COLLECTION = r"\b(?:collections?|collect(?:ed)?|box\s*office|earnings?|gross(?:ed)?)\b|కలెక్షన్|వసూళ్|कमाई|कलेक्शन"
WEATHER = r"\b(?:weather|temperature|forecast|rain)\b|వాతావరణ|వర్షం|ఉష్ణోగ్రత|मौसम|तापमान"
NEWS = r"\b(?:news|headlines?|happened|breaking|updates?)\b|న్యూస్|వార్త|खबर|ख़बर|समाचार"
PRICE = r"\b(?:price|rate|cost|worth)\b|ధర|రేటు|कीमत|भाव|दाम"
OFFERS = r"\b(?:offers?|discounts?|deals?|promotions?|coupons?|cashback|availability|available|in stock|out of stock)\b|ఆఫర్|ఆఫర్లు|ఆఫర్స్|డిస్కౌంట్|తగ్గింపు|అందుబాటులో|ఆఫర్ల|ऑफर|छूट|उपलब्ध"
SPORT = r"\b(?:match|score|won|winner|sports?|cricket|football)\b|మ్యాచ్|గెలిచ|స్కోర్|मैच|जीत|स्कोर"
RELEASE = r"\b(?:releas\w*|launch\w*)\b|విడుదల|రిలీజ్|रिलीज़|रिलीज"
REVIEW = r"\b(?:reviews?|rating|reception|public talk|reactions?)\b|రివ్యూ|సమీక్ష|रिव्यू|समीक्षा"
TODAY = r"\b(?:today(?:'s)?|ivala|ee\s*roju|aaj)\b|ఈరోజు|నేడు|आज"
CURRENT = r"\b(?:latest|current|recent(?:ly)?|trending|right now|this week|this month|this year|ippudu|abhi)\b|ఇప్పుడు|తాజా|ఇటీవల|अभी|ताज़ा|ताजा|हाल"
MONTHS = r"January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
DATE = re.compile(rf"\b(?:20\d{{2}}-\d{{2}}-\d{{2}}|(?:{MONTHS})\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+20\d{{2}})?|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MONTHS})(?:\s+20\d{{2}})?|20\d{{2}})\b", re.I)
INTRO = re.compile(r"^(?:(?:hey|hi|bro|bluye|bluey|blu|blue)[,!\s]+|(?:could you|can you|please|tell me|what is|what are|how much did|how much|who won|what happened with|what happened|how is|what's)\s+|(?:the\s+)?(?:review|collections?|price|weather)\s+of\s+|(?:about|of)\s+|(?:idi|idhi|saare|sare|ivala|today|recent|ga|vachina|aina|nenu|cheppu|chepu|enti|emantaru|peru)\s+|(?:ఈరోజు|ఇప్పుడు|నేడు|आज|अभी)\s*)", re.I)
TAIL = re.compile(r"(?:\s+(?:entha|enta|enti|ela|undi|undo|kada|ayyindi|cheppu|chepu|chepthava|please|doing|performing|going|did|collect|collected|in|at|now|today|latest|recent|ga|sa|a|and|its|review|of)|ఎంత|ఏంటి|ఎలా ఉంది|ఎవరు|क्या है|कितनी|कितना|ने|की|है|कैसा है)$", re.I)
ALIASES = {"సిగ్మా": "Sigma", "హైదరాబాద్": "Hyderabad", "హైదరాబాద్‌లో": "Hyderabad", "हैदराबाद": "Hyderabad"}
SPOKEN_DAYS = dict(zip(("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth twenty-first twenty-second twenty-third twenty-fourth twenty-fifth twenty-sixth twenty-seventh twenty-eighth twenty-ninth thirtieth thirty-first").split(), range(1, 32)))
SPOKEN_DAYS.update(dict(zip("one two three four five six seven eight nine ten".split(), range(1, 11))))
TEMPORAL = r"today(?:'s)?|tomorrow(?:'s)?|yesterday(?:'s)?|tonight|this week|this month|this year|now|currently|latest|current|recent|ivala|ippudu"
FILLER = r"(?:(?:can|could) you (?:please )?(?:tell me)?|tell me|what is|what are|what's|how much(?: is| did)?|who won|please)"
GEOGRAPHY = ("Hyderabad", "Chennai", "Mumbai", "Delhi", "Bengaluru", "Bangalore", "Kolkata", "Pune", "India", "London", "New York")
MONTH_ALIASES = {"అక్టోబర్": "October", "అక్టోబరు": "October", "अक्टूबर": "October", "जनवरी": "January", "జనవరి": "January"}

def resolve_dates(text):
    """Canonicalize spoken day words only when attached to a month."""
    for native, canonical in MONTH_ALIASES.items():
        text = text.replace(native, canonical)
    words = "|".join(sorted((re.escape(x).replace(r"\-", "[- ]") for x in SPOKEN_DAYS), key=len, reverse=True))
    def convert(m):
        day = m["day"].casefold().replace(" ", "-")
        return f"{m['month']} {SPOKEN_DAYS[day]}"
    return re.sub(rf"\b(?P<month>{MONTHS})\s+(?P<day>{words})\b", convert, text, flags=re.I)

def conversational_head(text):
    previous = None
    while previous != text:
        previous = text
        text = re.sub(rf"^(?:{FILLER})(?:\s+|$)", "", text, flags=re.I).strip()
    return text

def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())

def has(text, pattern):
    return bool(re.search(pattern, text, re.I))

def _edges(text):
    text = text.strip(" ,?.!:;-\"'")
    for _ in range(12):
        # Leading title words such as "About Time" are not filler.
        head = text if re.match(r"^(?:about|of|blue)\s+", text, re.I) else INTRO.sub("", text)
        cleaned = TAIL.sub("", head.strip(" ,?.!:;-\"'")).strip(" ,?.!:;-\"'")
        if cleaned == text:
            break
        text = cleaned
    return text

@dataclass(frozen=True)
class SearchIntent:
    original_text: str
    normalized_text: str
    entity: str = ""
    entity_type: str = "topic"
    topic: str = "general"
    metric: str = ""
    timeframe: str = ""
    location: str = ""
    language: str = "en"
    search_query: str = ""
    requires_realtime: bool = False
    explicit_dates: tuple[str, ...] = ()
    entity_aliases: tuple[str, ...] = ()
    reason: str = "ordinary_conversation"
    entity_confidence: float = 0.5

    def cache_key(self):
        semantic = {k: v for k, v in asdict(self).items() if k in ("entity", "entity_type", "topic", "metric", "timeframe", "location", "search_query", "explicit_dates")}
        return "v5:" + json.dumps(semantic, sort_keys=True, ensure_ascii=False).casefold()

    def fallback_queries(self):
        if self.entity_type == "company" and self.entity:
            ticker = "AAPL" if self.entity == "Apple" else ""
            base = normalize(self.entity + " " + ticker + " stock price " + " ".join(self.explicit_dates) + " " + self.timeframe)
        elif self.entity_type == "product" and self.metric == "price" and self.entity:
            base = normalize(self.entity + " price " + self.location + " " + " ".join(self.explicit_dates) + " " + self.timeframe)
        elif self.metric == "box_office_collection" and self.entity:
            base = normalize(self.entity + " movie collection box office " + " ".join(self.explicit_dates) + " " + self.timeframe)
        elif self.metric == "release" and self.entity_confidence < .7:
            base = normalize(self.entity + " " + self.location + " films released on " + " ".join(self.explicit_dates) + " " + self.timeframe)
            alternate = normalize(" ".join(self.explicit_dates) + " " + self.entity + " " + self.location + " cinema theatrical release dates " + self.timeframe)
            return tuple(q for q in dict.fromkeys((base, alternate)) if q and q != self.search_query)[:2]
        else:
            base = self.search_query
        return tuple(q for q in dict.fromkeys((base,)) if q and q != self.search_query)[:2]

def build_query(intent, relative=True):
    metric = {"box_office_collection": "box office collection", "review": "review", "reception": "public reception review", "release": "releases", "price": "price", "score": "score", "winner": "winner"}.get(intent.metric, "")
    label = {"movie": "movie", "weather": "weather", "news": "news", "sports": "match", "clock": "time"}.get(intent.topic, "")
    parts = [intent.entity, label, metric]
    if intent.location and intent.location.casefold() != intent.entity.casefold():
        parts.append(intent.location)
    if intent.explicit_dates:
        parts.extend(intent.explicit_dates)
    elif relative or intent.timeframe != "latest":
        parts.append(intent.timeframe)
    return normalize(" ".join(p for p in parts if p))

def understand(text, now: datetime, country=""):
    q = resolve_dates(normalize(text))
    language = "te" if has(q, r"[\u0c00-\u0c7f]") else "hi" if has(q, r"[\u0900-\u097f]") else "te-Latn" if has(q, r"\b(entha|enti|ivala|ela|undi|ayyindi|kada|cheppu|chepuku|cinemalu|evaru|gelicharu|matladakapoy|ememi|unnai)\b") else "hi-Latn" if has(q, r"\b(aaj|kya|kitna|kitni|abhi)\b") else "en"
    explicit = tuple(m.group(0) for m in DATE.finditer(q))
    timeframe = "today" if has(q, TODAY) else "yesterday" if has(q, r"\byesterday\b|నిన్న|कल") else next((t for t in ("this week", "this month", "this year", "tonight") if t in q.casefold()), "")
    if not timeframe and has(q, CURRENT):
        timeframe = "latest"
    definitional = has(q, r"^(?:(?:can|could|would|will) you\s+|please\s+|tell me\s+)?(?:what is|what are|define|explain|why|meaning of|tell me a story|tell me a joke)\b") and not timeframe and not explicit
    topic, metric, kind = "general", "", "topic"
    if has(q, WEATHER):
        topic = "weather"
    elif has(q, r"\bgold\b|బంగార|सोने|सोना") and has(q, PRICE):
        topic, metric, kind = "price", "price", "commodity"
    elif has(q, r"\b(?:stocks?|shares?|NASDAQ|NYSE|AAPL)\b"):
        topic, metric, kind = "price", "price", "company"
    elif MOVIE.search(q) or has(q, COLLECTION):
        topic, kind = "movie", "movie"
        metric = "box_office_collection" if has(q, COLLECTION) else "release" if has(q, RELEASE) else "reception" if has(q, r"public talk|reception|reactions?|\bdoing\b|\bperforming\b") else "review" if has(q, REVIEW) else ""
    elif has(q, OFFERS):
        topic, metric, kind = "product", "offers", "product"
    elif has(q, PRICE) or has(q, r"\b(?:stocks?|shares?|bitcoin|crypto|sensex|nifty)\b"):
        topic, metric, kind = "price", "price", "product"
    elif has(q, SPORT):
        topic, metric, kind = "sports", "winner" if has(q, r"\b(?:won|winner)\b|గెలిచ|जीत") else "score", "team"
    elif has(q, NEWS):
        topic = "news"
    elif has(q, RELEASE):
        topic, metric, kind = "product", "release", "product"
    elif has(q, r"\btime\s+(?:in|at)\s+\w+"):
        topic = "clock"
    elif timeframe and has(q, r"\b(?:election|president|minister|ceo|event|happening)\b|ఎన్నిక|चुनाव"):
        topic = "news"
    current = topic != "general" and (bool(metric) or bool(timeframe) or bool(explicit) or topic in ("weather", "sports", "news", "clock"))
    if definitional and topic in ("general", "weather", "news"):
        current = False
    if topic == "movie" and not metric and not timeframe and not explicit:
        current = False
    body = conversational_head(q)
    for date in explicit:
        body = body.replace(date, " ")
    body = _edges(normalize(body))
    if topic == "movie":
        marker = MOVIE.search(body) or re.search(COLLECTION + "|" + REVIEW, body, re.I)
        if marker:
            body = _edges(body[:marker.start()]) or _edges(body[marker.end():])
        body = re.split(COLLECTION + "|" + REVIEW + "|" + RELEASE, body, maxsplit=1, flags=re.I)[0]
    elif topic == "weather":
        pieces = re.split(WEATHER, body, maxsplit=1, flags=re.I)
        body = pieces[0] or (pieces[1] if len(pieces) > 1 else "")
        body = re.sub(r"^\s*(?:in|at|for)\s+", "", body, flags=re.I)
    elif topic == "price":
        body = "gold" if has(q, r"\bgold\b|బంగార|सोने|सोना") else re.split(PRICE + r"|\b(?:stocks?|shares?)\b", body, maxsplit=1, flags=re.I)[0]
    elif topic == "sports":
        body = re.split(SPORT, body, maxsplit=1, flags=re.I)[0]
    elif topic == "news":
        pieces = re.split(NEWS, body, maxsplit=1, flags=re.I)
        body = pieces[0]
        if len(pieces) > 1 and (not body.strip() or body.casefold().strip() in ("latest", "current", "recent")):
            body = re.sub(r"^\s*(?:about|on|with)\s+", "", pieces[1], flags=re.I)
        if has(body, r"^(?:actor|actress|director|president|minister|ceo|person)\s+"):
            kind = "person"
            body = re.sub(r"^(?:actor|actress|director|president|minister|ceo|person)\s+", "", body, flags=re.I)
    elif topic == "clock":
        body = re.split(r"\btime\s+(?:in|at)\s+", q, maxsplit=1, flags=re.I)[-1]
    elif topic == "product":
        body = re.split(RELEASE, body, maxsplit=1, flags=re.I)[0]
    raw = _edges(normalize(body))
    raw = re.sub(r"\s+lo$", "", raw, flags=re.I)
    raw = re.sub(rf"^(?:{TEMPORAL})(?:\s+|$)", "", raw, flags=re.I)
    entity = ALIASES.get(raw, raw)
    if topic == "price" and kind in ("product", "company"):
        entity = re.sub(r"^(?:the|a|an)\s+", "", entity, flags=re.I)
        raw = entity
    if re.fullmatch(rf"(?:{TEMPORAL}|{FILLER})", entity, re.I):
        entity = ""
        raw = ""
    if entity.casefold() in ("who", "what", "the", "today", "latest", "now", "ivala", "ee roju", "ఈరోజు", "movies", "cinemalu", "telugu", "recent"):
        entity = ""
    if topic in ("weather", "clock"):
        kind = "location"
    location = entity if topic in ("weather", "clock") else "India" if topic == "price" and kind == "commodity" and country.upper() == "IN" else ""
    if has(q, r"\bTelugu\b|cinemalu") and topic == "movie" and not entity:
        location = "Telugu"
    intent = SearchIntent(text, q, entity, kind, topic, metric, timeframe, location, language, "", current, explicit, tuple(dict.fromkeys(x for x in (entity, raw) if x)), "current_topic" if current else "ordinary_conversation")
    # Keep the user's search wording: entity parsing must not reconstruct titles.
    search = conversational_head(q).strip(" ?!.,")
    search = re.sub(r"\s+(?:entha|enta|enti|ela|undi|kada|ayyindi|cheppu|lo)\b", "", search, flags=re.I)
    search = re.sub(r"\bcollections\b", "collection", search, flags=re.I)
    if language in ("te", "hi"):
        # Translate only recognized search concepts, never unknown entity names.
        for original, canonical in ALIASES.items():
            search = search.replace(original, canonical)
        for pattern, canonical in ((TODAY, "today"), (CURRENT, "latest"), (WEATHER, "weather"), (PRICE, "price"), (COLLECTION, "collection")):
            search = re.sub(pattern, canonical, search, flags=re.I)
        search = re.sub(r"బంగారం|బంగారు|सोने|सोना", "gold", search)
        search = re.sub(r"సినిమా|ఫిల్మ్|फिल्म", "movie", search)
        search = re.sub(r"ఎంత|ఏంటి|ఎలా ఉంది|क्या है|का|की", " ", search)
    confidence = .5 if entity else 0.0
    aliases = intent.entity_aliases
    if topic == "price" and entity.casefold() in ("apple", "apple inc", "aapl"):
        entity, kind, aliases, confidence = "Apple", "company", ("Apple", "Apple Inc", "AAPL"), .95
    if metric == "release":
        confidence = .35 if entity else 0.0
    if topic == "price" and kind == "commodity":
        location = next((city for city in GEOGRAPHY if has(q, rf"\b{re.escape(city)}\b")), "")
        location = location or next((canonical for native, canonical in ALIASES.items() if canonical == "Hyderabad" and native in q), "")
    if topic == "movie" and metric == "release":
        if re.fullmatch(r"(?:top\s+(?:five|\d+)|new|latest|recent|upcoming)", entity, re.I):
            entity, aliases, confidence = "", (), 0.0
        if has(q, r"\bTelugu\b|cinemalu|తెలుగు"):
            location = "Telugu"
    if topic == "movie" and metric == "release" and language == "te-Latn" and has(q, r"matladakapoy|ememi|unnai|chepuku|cinemalu"):
        entity, aliases, confidence = "", (), 0.0
        location = "Telugu" if has(q, r"\bTelugu\b|cinemalu") else ""
        search = normalize(location + " movie releases " + " ".join(explicit) + " " + timeframe)
    elif topic == "movie" and metric == "box_office_collection" and entity and not MOVIE.search(search):
        search = normalize(entity + " movie collection " + " ".join(explicit) + " " + timeframe)
    elif topic == "price" and kind == "product" and entity:
        search = normalize(entity + " price " + " ".join(explicit) + " " + timeframe)
    return replace(intent, entity=entity, entity_type=kind, entity_aliases=aliases,
                   entity_confidence=confidence, location=location, search_query=normalize(search))

_legacy_understand = understand

def clear_normal(text):
    """Only decisive conversational/educational requests bypass the classifier."""
    return has(normalize(text), r"^(?:explain\b|define\b|how (?:does|do)\b|tell me a (?:joke|story)\b|what (?:is|are) (?:a |an |the )?(?:movie ratings?|stock markets?|cricket rules)\b|hello\b|hi\b)")

def understand(text, now: datetime, country=""):
    intent = _legacy_understand(text, now, country)
    q = normalize(text)
    if clear_normal(q):
        return replace(intent, requires_realtime=False, reason="clear_normal")
    categories = (
        (r"humidity|wind speed|sunrise|sunset|rainfall|vaathavaranam|varsham|వాతావరణ|వర్షం|मौसम", "weather", "", "location"),
        (r"basketball|tennis|points table|standings|fixtures|match results|(?:match|cricket|football|sports) schedule|స్కోర్|स्कोर", "sports", "score", "team"),
        (r"exchange rate|currency rate|silver price|current market", "price", "price", "product"),
        (r"latest developments|live updates|what happened today", "news", "", "topic"),
        (r"latest version|new version|release date|newly launched|product launch|software update|current specifications|latest features|latest update", "product", "release", "product"),
    )
    if not intent.requires_realtime:
        for pattern, topic, metric, kind in categories:
            if has(q, pattern):
                intent = replace(intent, topic=topic, metric=metric, entity_type=kind, requires_realtime=True, reason="expanded_topic")
                break
    movie = re.search(r"(?:rating|reviews?|public talk|box office|collection)\s+(?:of|for|on)\s+(.+?)[?.!]*$|^is\s+(.+?)\s+worth watching|^what is\s+(.+?)['’]s\s+(?:IMDb\s+)?rating", q, re.I)
    title = next((g for g in movie.groups() if g), "") if movie else ""
    possessive = re.search(r"(?:what is\s+)?(.+?)['’]s\s+IMDb rating", q, re.I)
    if possessive:
        title = possessive[1]
    if title and not has(title, r"^(?:a|an|the new movie|movie|film)\b"):
        intent = replace(intent, entity=title.strip(), topic="movie", entity_type="movie", metric="box_office_collection" if has(q, COLLECTION) else "review", requires_realtime=True, search_query=title.strip()+" movie review", entity_confidence=.8, reason="movie_question")
    if has(q, r"IMDb|audience response|opening weekend|first.day collection|worldwide collection|రేటింగ్|సినిమా.*సమీక్ష|movie ka review"):
        intent = replace(intent, topic="movie", entity_type="movie", metric="review", requires_realtime=True, reason="movie_metric")
    return intent

def prepare(query, now):
    intent = understand(query, now)
    return intent.search_query, intent.topic == "movie"

def relevant(result, search_query, movie):
    from assistant.realtime.validation import assess
    return assess(result, understand(search_query, datetime.now()), datetime.now()).relevant
