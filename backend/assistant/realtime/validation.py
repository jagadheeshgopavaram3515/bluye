"""Deterministic identity/topic/metric checks and compact evidence records."""
from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import re
from urllib.parse import urlparse, parse_qsl, urlencode, urlunparse

from assistant.realtime.providers import SearchResult
from assistant.realtime.query import SearchIntent, normalize, has, MOVIE, COLLECTION, WEATHER, PRICE, SPORT, NEWS, RELEASE, REVIEW, DATE, resolve_dates

SOCIAL = {"facebook.com", "instagram.com", "youtube.com", "youtu.be", "tiktok.com", "x.com", "twitter.com"}
TRUSTED = {"reuters.com", "apnews.com", "thehindu.com", "indianexpress.com", "bbc.com", "sacnilk.com", "boxofficemojo.com", "imdb.com", "weather.com", "imdb.com"}
UNITS = r"crores?|cr\b|lakhs?|L\b|millions?|billions?|trillions?|కోట(?:ి|్లు|్ల)|లక్ష(?:లు|ల)?"
MONEY = re.compile(rf"(?P<currency>₹|\$|€|£|రూ\.?|\b(?:Rs\.?|INR|USD|EUR|GBP))\s*(?P<number>\d(?:[\d,]*\d)?(?:\.\d+)?)\s*(?P<unit>{UNITS})?", re.I)
AMOUNTS = re.compile(MONEY.pattern + rf"|(?P<bare_number>\d(?:[\d,]*\d)?(?:\.\d+)?)\s*(?P<bare_unit>{UNITS})", re.I)
REGIONAL = {"v6velugu.com", "asianetnews.com"}

def tokens(text):
    # Keep combining marks in Telugu/Hindi words; ASCII \w tokenization loses them.
    return tuple(normalize(re.sub(r"[^\w\u0900-\u097f\u0c00-\u0c7f]+", " ", text.casefold())).split())

def identity_match(entity, text):
    wanted = tokens(entity)
    seen = tokens(text)
    if not wanted:
        return True
    return any(seen[i:i+len(wanted)] == wanted for i in range(len(seen)))

def canonical_url(url):
    parsed = urlparse(url)
    query = urlencode([(k, v) for k, v in parse_qsl(parsed.query) if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid", "ref")])
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower().removeprefix("www."), parsed.path.rstrip("/"), "", query, ""))

def publication_date(value, now):
    if not value:
        return None
    relative = re.search(r"(\d+)\s+(minute|hour|day|week)s?\s+ago", value, re.I)
    if relative:
        return now - timedelta(seconds=int(relative[1])*{"minute":60,"hour":3600,"day":86400,"week":604800}[relative[2].lower()])
    if value.casefold() in ("today", "just now", "yesterday"):
        return now - timedelta(days=value.casefold() == "yesterday")
    cleaned = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", value)
    cleaned = re.sub(r" UTC$", "+00:00", cleaned)
    cleaned = re.sub(r"\bSept\b", "Sep", cleaned, flags=re.I)
    for fmt in ("%Y-%m-%d", "%B %d, %Y", "%B %d %Y", "%d %B %Y", "%d %b %Y", "%b %d, %Y", "%b %d %Y"):
        try:
            return datetime.strptime(cleaned, fmt).replace(tzinfo=now.tzinfo)
        except ValueError:
            pass
    try:
        date = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        return date.replace(tzinfo=now.tzinfo) if date.tzinfo is None else date
    except ValueError:
        return None

@dataclass(frozen=True)
class NumericClaim:
    number: str
    currency: str
    unit: str
    date: str
    scope: str
    period: str
    subject: str = ""
    metric: str = ""
    text: str = ""

@dataclass(frozen=True)
class Evidence:
    result: SearchResult
    score: int
    relevant: bool
    usable: bool
    reasons: tuple[str, ...]
    confidence: str
    extracted_text: str = ""
    claims: tuple[NumericClaim, ...] = ()
    classification: str = "POTENTIALLY_RELEVANT"
    source_quality: str = "UNKNOWN"

def local_claims(text, result, intent, now):
    """Bind each amount to a local subject/predicate, never page-wide keywords."""
    claims = []
    aliases = intent.entity_aliases or (intent.entity,)
    header_identity = not intent.entity or any(identity_match(a, result.title) for a in aliases if a)
    for m in AMOUNTS.finditer(text):
        left = max(text.rfind(";", 0, m.start()), text.rfind(". ", 0, m.start()), text.rfind("!", 0, m.start())) + 1
        ends = [p for p in (text.find(";", m.end()), text.find(". ", m.end()), text.find("!", m.end())) if p >= 0]
        right = min(ends) if ends else len(text)
        local = text[max(left, m.start()-160):min(right, m.end()+100)]
        before = text[max(left, m.start()-120):m.start()]
        subject_ok = not intent.entity or any(identity_match(a, local) for a in aliases if a) or header_identity
        if not subject_ok:
            continue
        if intent.entity_type == "company":
            # The nearest share/stock subject must govern this amount. Product
            # prices and analyst targets are not observed share prices.
            stock = list(re.finditer(r"\b(?:shares?|stock(?: price)?|AAPL)\b", before, re.I))
            bridge = before[stock[-1].start():] if stock else ""
            bound = bool(stock) and has(bridge, r"\b(?:at|to|is|was|price|priced|trading|closed|closing|opened|rose|fell|quote)\b") and not has(bridge, r"\b(?:iPhone|phone|product|cost|launch|target|dividend|revenue)\b")
            if not bound:
                continue
        elif intent.metric == "box_office_collection":
            bound = has(local, COLLECTION + r"|\b(?:earned|earns|garnered|nett|net|gross)\b|నెట్|గ్రాస్|వసూల|రాబట్ట|కలెక్ష")
            if not bound or has(local, r"\b(?:camera|lens|plot|story|budget|costs?|target|aiming)\b|కథ|కంటైనర్"):
                continue
        elif intent.entity_type == "commodity":
            if not has(local, r"\b(?:gold|karat|carat|22K|24K|gram|10g)\b"):
                continue
            if before.rstrip().endswith(("+", "-")) or has(local, r"monthly avg|highest rate|lowest rate"):
                continue
        elif intent.entity_type == "product" and intent.metric == "price":
            if not has(local, PRICE + r"|\b(?:MRP|starting|from|buy)\b") and not header_identity:
                continue
            if has(local, r"\b(?:EMI|monthly|per month|cashback|saving|save|trade.in)\b"):
                continue
        scopes = list(re.finditer(r"\b(?:worldwide|global|India|domestic|overseas|nett?|gross)\b|నెట్|గ్రాస్|ఇండియా|ప్రపంచ", local, re.I))
        position = m.start()-max(left, m.start()-160)
        nearest = min(scopes, key=lambda s: abs(s.start()-position)).group(0) if scopes else ""
        pm = re.search(r"\b(?:day\s*\d+|\d+\s+days|opening weekend|opening day|week\s*\d+|lifetime|total|cumulative|per\s+(?:gram|10\s*grams?|ounce))\b|తొలిరోజు", local, re.I)
        dm = next((x.group(0) for x in DATE.finditer(local) if publication_date(x.group(0), now)), "")
        claims.append(NumericClaim(m["number"] or m["bare_number"], m["currency"] or "", m["unit"] or m["bare_unit"] or "", dm, nearest, pm.group(0) if pm else "", intent.entity, intent.metric, local))
    return tuple(claims)

def assess(result: SearchResult, intent: SearchIntent, now: datetime, extracted="") -> Evidence:
    text = resolve_dates(normalize(f"{result.title}. {result.snippet}. {extracted}"))
    score, reasons = 0, []
    parsed = urlparse(result.url)
    host = (parsed.hostname or "").removeprefix("www.")
    valid_source = parsed.scheme in ("http", "https") and bool(host) and bool(result.title)
    aliases = intent.entity_aliases or (intent.entity,)
    matched = not intent.entity or any(identity_match(alias, text) for alias in aliases)
    if intent.entity_type == "company" and intent.entity == "Apple" and has(text, r"Apple Hospitality|\bAPLE\b") and not has(text, r"\bAAPL\b"):
        matched = False
    if matched:
        score += 4 if intent.entity else 1
    else:
        reasons.append("entity_mismatch")
    patterns = {"movie": MOVIE.pattern + r"|theat\w*|tollywood|kollywood|దర్శక|సినిమా|फिल्म",
                "weather": WEATHER, "price": PRICE + r"|\b(?:trading|stocks?|shares?|NASDAQ|NYSE|per gram|22k|24k|buy|MRP|GB)\b|₹",
                "sports": SPORT, "news": NEWS + r"|\b(?:announced|reported|election|president|minister|ceo)\b",
                "product": RELEASE, "clock": r"\b(?:time|timezone|GMT|UTC)\b"}
    topic_ok = has(text, patterns.get(intent.topic, r".+"))
    if topic_ok:
        score += 3
    else:
        reasons.append("topic_mismatch")
    metric_pattern = {"box_office_collection": COLLECTION, "review": REVIEW, "reception": REVIEW, "release": RELEASE,
                      "price": PRICE + r"|\b(?:trading|stocks?|shares?|NASDAQ|NYSE|MRP|starting)\b|₹", "score": SPORT, "winner": r"\b(?:won|winner|beat|defeated)\b|గెలిచ|जीत"}.get(intent.metric, "")
    metric_ok = not metric_pattern or has(text, metric_pattern)
    if metric_ok:
        score += 2
    else:
        reasons.append("metric_missing")
    location_ok = not intent.location or identity_match(intent.location, text) or intent.location == intent.entity and matched
    if intent.location == "Telugu":
        location_ok = has(text, r"\b(?:Telugu|Tollywood)\b|తెలుగు")
    if not location_ok:
        reasons.append("location_mismatch")
    else:
        score += 1
    publication = publication_date(result.published_at, now)
    # Dates in article content describe the event/measurement; metadata describes
    # publication. Release matching must never use a publication date alone.
    content_dates = [(m.group(0), publication_date(m.group(0), now)) for m in DATE.finditer(text)]
    event_date = next((d for _, d in content_dates if d is not None), None)
    date = event_date if intent.topic in ("price", "weather", "sports") else publication or event_date
    years = re.findall(r"\b20\d{2}\b", " ".join(intent.explicit_dates))
    date_ok = not years or all(year in text or year in result.published_at for year in years)
    for explicit in intent.explicit_dates:
        if len(explicit) > 4:
            date_tokens = tokens(re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", explicit))
            haystack = tokens(re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text + " " + result.published_at))
            date_ok = date_ok and all(token in haystack for token in date_tokens)
    if date and (intent.timeframe or intent.topic in ("weather", "sports")) and not intent.explicit_dates:
        max_days = 1 if intent.timeframe in ("today", "tonight") or intent.topic == "weather" else 2 if intent.timeframe == "yesterday" else 7 if intent.timeframe == "this week" else 31
        date_ok = date_ok and -1 <= (now-date).total_seconds()/86400 <= max_days
    if not date_ok:
        reasons.append("timeframe_mismatch")
    else:
        score += int(bool(date))
    if intent.timeframe and not date and not intent.explicit_dates:
        embedded = next((publication_date(m.group(0), now) for m in DATE.finditer(text) if len(m.group(0)) > 4), None)
        if embedded is not None:
            date = embedded
            date_ok = -1 <= (now-date).total_seconds()/86400 <= (1 if intent.timeframe == "today" or intent.topic == "weather" else 31)
            if not date_ok:
                reasons.append("timeframe_mismatch")
    if host in TRUSTED or host.endswith(".gov.in"):
        score += 1
    identity_ok = matched or intent.entity_confidence < .7
    named_movie = re.match(r"^(.+?)\s+(?:movie|film)\b", result.title, re.I)
    if intent.topic == "movie" and intent.entity and not matched and named_movie and intent.metric != "release":
        # Uncertain spelling permits investigation, not substitution with a
        # result explicitly identifying a different film.
        identity_ok = False
    relevant = valid_source and topic_ok and (matched or intent.entity_confidence < .7)
    if intent.metric == "release":
        # A film called October is not a release-list candidate just because the
        # title shares a date word. Require event or requested-language context.
        relevant = relevant and (metric_ok or location_ok and bool(intent.location))
    if intent.entity_type == "product" and has(intent.entity, r"\biPhone\b") and has(result.title, r"\biPhone\s*\d+") and not matched:
        relevant = False
        identity_ok = False
    if not valid_source:
        reasons.append("source_missing")
    date_label = next((label for label, d in content_dates if d is not None), "")
    scope = next((m.group(0) for m in re.finditer(r"\b(?:worldwide|global|India|domestic|overseas|net|gross)\b", text, re.I)), "")
    scope = " ".join(dict.fromkeys(re.findall(r"\b(?:worldwide|global|India|domestic|overseas|net|gross)\b", text, re.I)))
    period_match = re.search(r"\b(?:day\s*\d+|\d+(?:st|nd|rd|th)?\s+day|opening weekend|opening day|week\s*\d+|lifetime|total|cumulative|per\s+(?:gram|10\s*grams?|ounce))\b", text, re.I)
    period = period_match.group(0) if period_match else ""
    claims = local_claims(text, result, intent, now)
    if intent.timeframe == "today" and intent.entity_type == "commodity":
        dated = tuple(c for c in claims if (measurement := publication_date(c.date, now)) is not None and measurement.date() == now.date())
        if dated:
            claims = dated
    substantive = len((result.snippet + " " + extracted).strip()) >= 25
    numeric = intent.metric in ("box_office_collection", "price")
    if intent.metric == "box_office_collection" and not intent.entity:
        relevant = False
        reasons.append("movie_identity_unspecified")
    numeric_ok = bool(claims) and (intent.metric != "box_office_collection" or bool(intent.entity)) and (intent.entity_type != "commodity" or all(c.currency for c in claims))
    if numeric and not numeric_ok:
        reasons.append("metric_bound_numeric_claim_missing")
    freshness_required = bool(intent.timeframe) or intent.topic in ("weather", "sports")
    freshness_ok = not freshness_required or date is not None and date_ok
    if result.kind == "finance_results" and intent.entity_type == "company":
        observation = publication_date(result.observed_at, now)
        fresh_quote = observation is not None and 0 <= (now-observation).total_seconds() <= 86400
        freshness_ok = fresh_quote and bool(result.measurement_at)
        if not freshness_ok:
            reasons.append("quote_observation_or_market_timestamp_missing")
    if intent.metric == "release" and intent.explicit_dates:
        freshness_ok = date_ok
        # Only event content can establish the requested release date.
        for explicit in intent.explicit_dates:
            wanted = tokens(re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", explicit))
            seen = tokens(re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text))
            freshness_ok = freshness_ok and all(t in seen for t in wanted)
    if not freshness_ok:
        reasons.append("currentness_unverified")
    social = host in SOCIAL or any(host.endswith("."+d) for d in SOCIAL)
    if social:
        reasons.append("social_not_independent_evidence")
    source_quality = "LOW" if social else "HIGH" if any(host == d or host.endswith("."+d) for d in TRUSTED) else "MEDIUM" if any(host == d or host.endswith("."+d) for d in REGIONAL) else "UNKNOWN"
    score += 1 if source_quality == "MEDIUM" else -1 if source_quality == "UNKNOWN" else 0
    usable = valid_source and identity_ok and topic_ok and location_ok and date_ok and metric_ok and substantive and (not numeric or numeric_ok) and freshness_ok and not social
    confidence = "high" if usable and source_quality == "HIGH" and score >= 11 else "medium" if usable and source_quality != "UNKNOWN" else "low"
    classification = "CLEARLY_RELEVANT" if usable else "POTENTIALLY_RELEVANT" if relevant and not social else "CLEARLY_IRRELEVANT"
    return Evidence(result, score, relevant, usable, tuple(reasons), confidence, extracted, claims, classification, source_quality)

def validate(results, intent, now):
    evidence, seen_urls, seen_content = [], set(), set()
    for result in results[:5]:
        url = canonical_url(result.url)
        content = normalize(result.title + " " + result.snippet).casefold()
        if url in seen_urls or content in seen_content:
            continue
        seen_urls.add(url)
        seen_content.add(content)
        evidence.append(assess(result, intent, now))
    return sorted(evidence, key=lambda e: (e.usable, e.relevant, e.score), reverse=True)

def answer_supported(answer, evidence, intent):
    """Reject unsupported numeric output; keep source claims scoped verbatim.

    This is a bounded guard, not general semantic entailment. Numeric answers
    use a deterministic evidence reply if the model changes/drops their scope.
    """
    if intent.metric == "release" and not any(re.search(r"\b20\d{2}\b", d) for d in intent.explicit_dates):
        source_years = set(re.findall(r"\b20\d{2}\b", " ".join(e.result.title for e in evidence)))
        if source_years and not source_years.intersection(re.findall(r"\b20\d{2}\b", answer)):
            return False
    if intent.metric not in ("box_office_collection", "price"):
        return True
    source_numbers = {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", " ".join(e.result.title + " " + e.result.snippet + " " + e.extracted_text + " " + e.result.published_at for e in evidence))}
    if any(number.replace(",", "") not in source_numbers for number in re.findall(r"\d[\d,]*(?:\.\d+)?", answer)):
        return False
    claims = [c for e in evidence for c in e.claims]
    if intent.metric == "box_office_collection" and has(answer, r"\b(?:total|lifetime)\b|మొత్తం") and not any(has(c.period, r"\b(?:total|lifetime|cumulative)\b") for c in claims):
        return False
    output = list(AMOUNTS.finditer(answer))
    if not output:
        return False
    for m in output:
        number = m["number"] or m["bare_number"]
        compatible = [c for c in claims if c.number.replace(",", "") == number.replace(",", "") and c.currency.casefold() == (m["currency"] or "").casefold() and c.unit.casefold() == (m["unit"] or m["bare_unit"] or "").casefold()]
        def date_present(c):
            if not c.date or c.date.casefold() in answer.casefold():
                return True
            expected = publication_date(c.date, datetime.now())
            return expected is not None and any((actual := publication_date(d.group(0), datetime.now())) is not None and actual.date() == expected.date() for d in DATE.finditer(answer))
        if not compatible or not any(date_present(c) and all(t in answer.casefold() for t in tokens(c.scope + " " + c.period)) for c in compatible):
            return False
    if intent.entity_type == "company" and not local_claims(answer, SearchResult(intent.entity, "", "", ""), intent, datetime.now()):
        return False
    if intent.entity_type == "company" and any(e.result.kind == "finance_results" and e.result.market_closed for e in evidence) and not has(answer, r"\bclosed\b|ముగిస|బంద్|बंद"):
        return False
    return True
