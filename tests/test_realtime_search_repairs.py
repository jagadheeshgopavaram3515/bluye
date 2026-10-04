"""Small deterministic checks for the repaired retrieval contracts."""
from datetime import datetime
from assistant.realtime.query import understand
from assistant.realtime.providers import SearchResult, BingLibraryProvider, DuckDuckGoProvider
from assistant.realtime.validation import assess

NOW = datetime(2026, 10, 4)

def test_query_preservation():
    for question, expected in (("Petta collections", "Petta movie collection"), ("Apple stocks", "Apple stocks"), ("Hyderabad gold price today", "Hyderabad gold price today"), ("October 2 movie releases", "October 2 movie releases"), ("The Dark Knight movie review", "The Dark Knight movie review")):
        intent = understand(question, NOW, "IN")
        assert intent.original_text == question
        assert intent.search_query == expected
    assert understand("Hyderabad gold price today", NOW).location == "Hyderabad"
    assert understand("Hyderabad lo weather ela undi", NOW).location == "Hyderabad"

def test_movie_collection_without_forced_date_or_period():
    result = SearchResult.from_url("Petta box office collection", "https://www.sacnilk.com/petta", "Petta movie earned Rs 232.92 crore worldwide at the box office.")
    intent = understand("Petta collections", NOW)
    assert intent.timeframe == ""
    assert assess(result, intent, NOW).usable

def test_stock_aliases_without_commodity_period():
    result = SearchResult.from_url("AAPL stock price", "https://finance.yahoo.com/quote/AAPL/", "Apple Inc shares are trading at $250.00 on NASDAQ.")
    assert assess(result, understand("Apple stocks", NOW), NOW).usable
    wrong = SearchResult.from_url("Apple Hospitality stock", "https://finance.yahoo.com/quote/APLE/", "Apple Hospitality REIT shares are trading at $15.00.")
    assert not assess(wrong, understand("Apple stocks", NOW), NOW).usable

def test_candidates_and_invalid_dates():
    result = SearchResult.from_url("Petta movie collection", "https://www.sacnilk.com/petta", "Petta movie box office collection report is available here.", "not-a-date")
    evidence = assess(result, understand("Petta collection today", NOW), NOW)
    assert not evidence.usable
    assert evidence.classification == "POTENTIALLY_RELEVANT"
    enriched = assess(result, understand("Petta collection today", NOW), NOW, "On October 4, 2026 Petta movie collection was Rs 232.92 crore worldwide.")
    assert enriched.usable

def test_release_uncertainty_and_provider_names():
    intent = understand("Mulee movie releases October 2nd", NOW)
    assert intent.entity_confidence < .7
    assert all("Mulee" in q and "October 2nd" in q for q in intent.fallback_queries())
    assert BingLibraryProvider.name == "bing_library"
    assert DuckDuckGoProvider.name == "duckduckgo_html"

def test_weather_cannot_use_wrong_location_or_old_date():
    intent = understand("Hyderabad lo weather ela undi", NOW)
    result = SearchResult.from_url("Hyderabad weather", "https://weather.com/hyderabad", "Hyderabad weather temperature is 30 degrees on October 4, 2025.")
    assert not assess(result, intent, NOW).usable

def test_interrogatives_and_temporal_fragments_never_entities():
    for prefix in ("What is", "What's", "Tell me", "Can you tell me", "How much is"):
        intent = understand(prefix + " today's gold price?", NOW, "IN")
        assert intent.entity == "gold"
        assert intent.location == ""
    assert understand("Who won today's match?", NOW).entity == ""
    for word in ("today", "today's", "tomorrow", "yesterday", "tonight", "this week", "this month", "now", "currently"):
        assert understand(word + " movie collection", NOW).entity == ""

def test_spoken_dates_and_romanized_release():
    for day in ("second", "2nd", "2"):
        intent = understand("October " + day + " movie releases", NOW)
        assert intent.explicit_dates
        assert "second" not in intent.search_query
    for day in ("first", "one", "1st"):
        assert understand("January " + day + " movie releases", NOW).explicit_dates
    q = "Telugu lo matladakapoy October second release aina cinema ememi unnai avi chepuku"
    intent = understand(q, NOW)
    assert intent.original_text == q
    assert intent.language == "te-Latn"
    assert intent.entity == ""
    assert intent.search_query == "Telugu movie releases October 2"
    assert "movie" in understand("Sigma collections entha", NOW).search_query
    assert all("movie" in x for x in understand("Sigma movie collection", NOW).fallback_queries())
    release = understand("Top five movie released on October 2nd Telugu top five movies", NOW)
    assert release.entity == ""
    assert release.location == "Telugu"
    assert all("Telugu" in x and "October 2nd" in x for x in release.fallback_queries())
    result = SearchResult.from_url("October 2 Movie Releases", "https://idreampost.com/movies", "తెలుగు సినిమా విడుదల October 2న. వివరాలు ఇప్పుడు అందుబాటులో ఉన్నాయి.")
    assert assess(result, understand("Telugu movie releases October 2", NOW), NOW).usable

def test_iphone_prices_never_stock_claims():
    intent = understand("Apple stocks", NOW)
    for snippet in ("Morgan Stanley expects the foldable iPhone to start between $2,300 and $2,500.", "Apple shares rose after it launched an iPhone costing $2,300."):
        result = SearchResult.from_url("Apple stock awaits an iPhone launch", "https://ibtimes.com/apple", snippet)
        assert not assess(result, intent, NOW).usable
    good = SearchResult.from_url("Apple stock price", "https://finance.yahoo.com/quote/AAPL", "Apple shares rose to $255.")
    assert assess(good, intent, NOW).usable

def test_product_price_does_not_keep_article_or_accept_wrong_variant():
    intent = understand("What is the iPhone 17 Pro cost?", NOW)
    assert intent.entity == "iPhone 17 Pro"
    assert intent.search_query == "iPhone 17 Pro price"
    listing = SearchResult.from_url("Apple iPhone 17 Pro | 256 GB", "https://shop.example/17pro", "Available to buy online. Price details on product page.")
    assert assess(listing, intent, NOW).classification == "POTENTIALLY_RELEVANT"
    assert assess(listing, intent, NOW, "iPhone 17 Pro 256 GB price is INR 134900.").usable
    wrong = SearchResult.from_url("Apple iPhone 17 Price", "https://shop.example/17", "Apple iPhone 17 price is INR 79900.")
    assert assess(wrong, intent, NOW).classification == "CLEARLY_IRRELEVANT"

def test_structured_stock_quote_keeps_observation_and_market_time_separate():
    from assistant.realtime.providers import SerpAPIProvider
    data = {"search_metadata": {"google_url": "https://www.google.com/search?q=Apple+AAPL", "processed_at": "2026-10-04 00:00:00 UTC"}, "answer_box": {"type": "finance_results", "stock": "AAPL", "exchange": "NASDAQ", "currency": "USD", "price": 255.0, "market": {"closed": True, "date": "2 Oct, 7:59 pm GMT-4"}}}
    results = SerpAPIProvider._parse(data)
    assert len(results) == 1
    assert results[0].measurement_at == "2 Oct, 7:59 pm GMT-4"
    assert results[0].observed_at == "2026-10-04 00:00:00 UTC"
    from datetime import timezone
    assert assess(results[0], understand("Apple stock price today", NOW), NOW.replace(tzinfo=timezone.utc)).usable

def test_telugu_claims_regional_quality_and_local_scope():
    intent = understand("Sigma movie collections", NOW)
    for amount, currency in (("రూ.2.35 కోట్ల నెట్", "రూ."), ("2.35 కోట్ల నెట్", ""), ("రూ.23 లక్షలు నెట్", "రూ.")):
        result = SearchResult.from_url("Sigma movie box office collection", "https://v6velugu.com/sigma", "Sigma సినిమా తొలిరోజు " + amount + " రాబట్టింది.")
        evidence = assess(result, intent, NOW)
        assert evidence.usable
        assert evidence.source_quality == "MEDIUM"
        assert evidence.claims[0].currency == currency
    result = SearchResult.from_url("Sigma movie collection", "https://telugu.asianetnews.com/sigma", "Sigma collected Rs 2 crore net; Sigma collected Rs 3 crore gross.")
    evidence = assess(result, intent, NOW)
    assert [c.scope for c in evidence.claims] == ["net", "gross"]

def test_late_worker_keeps_request_id_and_cannot_deliver_to_next_call():
    import threading
    from assistant.realtime.manager import _bounded_call
    from assistant.realtime.providers import REQUEST_ID
    release, completed = threading.Event(), threading.Event()
    slots = threading.BoundedSemaphore(2)
    seen = []
    def old():
        release.wait(1)
        seen.append(REQUEST_ID.get())
        completed.set()
        return "old"
    REQUEST_ID.set("request-A")
    try:
        try:
            _bounded_call(old, .01, slots)
            assert False, "caller should time out"
        except TimeoutError:
            pass
        REQUEST_ID.set("request-B")
        assert _bounded_call(lambda: REQUEST_ID.get(), .5, slots) == "request-B"
        release.set()
        assert completed.wait(.5)
        assert seen == ["request-A"]
    finally:
        release.set()
        REQUEST_ID.set("")
