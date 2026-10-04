"""Regression tests for the active, typed realtime search contract."""
import json
import tempfile
import sys
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from assistant.realtime.query import understand, prepare
from assistant.realtime.providers import SearchResult, SearchResponse, SearchStatus, SerpAPIProvider, DuckDuckGoProvider
from assistant.realtime.manager import RealTimeManager, RealtimeOutcome, RealtimeStatus, _bounded_call
from assistant.realtime.extractor import SourceExtractor
from assistant.realtime.validation import assess, validate, answer_supported
from assistant.realtime import cache

NOW = datetime(2026, 10, 4)
QUESTION = "Sigma movie collections entha"
GOOD = SearchResult("Sigma movie box office", "https://example.com/sigma", "Sigma movie collected ₹30 crore worldwide gross total as of October 4, 2026.", "example.com", "2026-10-04")
WRONG = SearchResult("Sigma company revenue", "https://example.com/company", "Sigma company is doing well with camera lenses and revenue.", "example.com", "2026-10-04")

def response(provider, status, results=()):
    return SearchResponse(provider, "query", status, list(results))

class IntentTests(unittest.TestCase):
    def test_required_examples(self):
        movie = understand(QUESTION, NOW, "IN")
        self.assertEqual((movie.entity, movie.topic, movie.metric, movie.language), ("Sigma", "movie", "box_office_collection", "te-Latn"))
        self.assertEqual(movie.search_query, "Sigma movie collection")
        self.assertEqual(movie.original_text, QUESTION)
        gold = understand("ivala gold rate entha", NOW, "IN")
        self.assertEqual((gold.entity, gold.location, gold.timeframe), ("gold", "", "today"))
        weather = understand("today Hyderabad weather ela undi", NOW)
        self.assertEqual(weather.search_query, "today Hyderabad weather")
        self.assertEqual(weather.entity_type, "location")

    def test_multilingual_current_questions(self):
        for q in ("What happened today?", "What is the latest news?", "What is today's gold price?", "How much did Sigma collect?", "What are the latest movie collections?", "Who won the match today?", "What is the weather today?", "సిగ్మా సినిమా కలెక్షన్స్ ఎంత?", "ఈరోజు బంగారం ధర ఎంత?", "ఈరోజు న్యూస్ ఏంటి?", "ఈరోజు మ్యాచ్ ఎవరు గెలిచారు?", "ఇప్పుడు హైదరాబాద్‌లో వాతావరణం ఎలా ఉంది?", "sigma collections entha", "ivala gold rate entha", "ivala news enti", "match evaru gelicharu", "hyderabad weather ela undi", "आज सोने का भाव क्या है?", "आज की खबरें क्या हैं?", "फिल्म ने कितनी कमाई की?", "Sigma movie collections entha?", "today gold rate entha?", "what happened with Sigma movie today?", "Hyderabad weather ela undi?"):
            with self.subTest(query=q):
                self.assertTrue(understand(q, NOW).requires_realtime)

    def test_titles_dates_and_unknown_asr_are_preserved(self):
        self.assertEqual(prepare("The Dark Knight movie review", NOW)[0], "The Dark Knight movie review")
        self.assertEqual(understand("About Time movie review", NOW).entity, "About Time")
        q = understand("Sigma collection in 2025", NOW)
        self.assertIn("2025", q.search_query)
        self.assertNotIn("2026", q.search_query)
        q = understand("October 2nd Telugu movies release", NOW)
        self.assertIn("October 2nd", q.search_query)
        self.assertNotIn("2026", q.search_query)
        self.assertEqual(understand("Sandeepish movie collections", NOW).entity, "Sandeepish")

    def test_conversational_edges_not_mandatory_search_terms(self):
        q = understand("Hey Blu, could you please tell me the review of Sigma Movie and its collection?", NOW)
        self.assertEqual(q.entity, "Sigma")
        self.assertEqual(q.metric, "box_office_collection")
        q = understand("October 2nd now cinemalu enti? Recent release cinemalu enti? Vati public talk enti?", NOW)
        self.assertEqual(q.entity, "")
        self.assertIn("Telugu", q.search_query)
        self.assertNotIn("enti", q.search_query)

    def test_non_search_commands_unchanged(self):
        for q in ("What is Python?", "Can you hear me now?", "What time is it?", "How are you today?", "navigate to Hyderabad", "play my favorite music", "call my mother", "tell me a story about a movie"):
            with self.subTest(query=q):
                self.assertFalse(understand(q, NOW).requires_realtime)

    def test_semantic_cache_key_and_fallback_queries(self):
        a = understand(QUESTION, NOW)
        b = understand("Sigma movie collections", NOW)
        self.assertEqual(a.cache_key(), b.cache_key())
        self.assertEqual(a.fallback_queries(), ("Sigma movie collection box office",))

    def test_people_and_weather_location_preserved(self):
        intent = understand("latest news about actor Raj Kumar", NOW)
        self.assertEqual((intent.entity, intent.entity_type), ("Raj Kumar", "person"))
        self.assertEqual(understand("weather in Hyderabad today", NOW).location, "Hyderabad")

class EvidenceTests(unittest.TestCase):
    def test_entity_topic_and_metric_required(self):
        intent = understand(QUESTION, NOW)
        self.assertTrue(assess(GOOD, intent, NOW).usable)
        self.assertFalse(assess(WRONG, intent, NOW).usable)
        other = SearchResult("BRO movie doing well", "https://example.com/bro", "BRO movie review: it is doing well in theaters.", "example.com", "2026-10-04")
        self.assertFalse(assess(other, understand("Sigma movie doing", NOW), NOW).usable)

    def test_unspecified_collection_does_not_require_date_scope_period(self):
        weak = SearchResult("Sigma movie box office", GOOD.url, "Sigma movie collected ₹30 crore.", GOOD.source)
        self.assertTrue(assess(weak, understand(QUESTION, NOW), NOW).usable)

    def test_stale_wrong_year_social_and_unnamed_movie_rejected(self):
        intent = understand(QUESTION, NOW)
        old = SearchResult(GOOD.title, GOOD.url, GOOD.snippet, GOOD.source, "2025-10-04")
        self.assertTrue(assess(old, intent, NOW).usable)
        self.assertFalse(assess(SearchResult(GOOD.title, "https://x.com/post/1", GOOD.snippet, "x.com", GOOD.published_at), intent, NOW).usable)
        self.assertFalse(assess(GOOD, understand("Sigma collection in 2025", NOW), NOW).usable)
        self.assertFalse(assess(GOOD, understand("फिल्म ने कितनी कमाई की?", NOW), NOW).usable)

    def test_valid_date_release_result_not_rejected_by_filler(self):
        intent = understand("October 2nd now cinemalu enti? Recent release cinemalu enti? Vati public talk enti?", NOW)
        result = SearchResult("Telugu movie releases October 2", "https://example.com/releases", "Telugu films released in theaters on October 2, with two new releases.", "example.com", "2026-10-02")
        self.assertTrue(assess(result, intent, NOW).usable)

    def test_equivalent_urls_and_syndicated_duplicates_deduplicated(self):
        duplicate = SearchResult(GOOD.title, GOOD.url + "?utm_source=other", GOOD.snippet, GOOD.source, GOOD.published_at)
        syndicated = SearchResult(GOOD.title, "https://other.example/sigma", GOOD.snippet, "other.example", GOOD.published_at)
        self.assertEqual(len(validate([GOOD, duplicate, syndicated], understand(QUESTION, NOW), NOW)), 1)

    def test_unsupported_numeric_answer_replaced(self):
        intent = understand(QUESTION, NOW)
        evidence = [assess(GOOD, intent, NOW)]
        self.assertFalse(answer_supported("Sigma collected ₹300 crore worldwide gross total on 2026-10-04.", evidence, intent))
        self.assertFalse(answer_supported("Sigma collected ₹30 crore.", evidence, intent))
        self.assertTrue(answer_supported("As of 2026-10-04, Sigma collected ₹30 crore worldwide gross total.", evidence, intent))

class ManagerTests(unittest.TestCase):
    def run_lookup(self, primary, fallback, extract=False):
        serp, ddg = Mock(name="serp"), Mock(name="ddg")
        serp.name, ddg.name = "serpapi", "duckduckgo"
        serp.search.return_value, ddg.search.return_value = primary, fallback
        manager = RealTimeManager()
        manager._extractor = Mock()
        with patch("assistant.realtime.manager.local_now", return_value=NOW), patch("assistant.realtime.manager.cache.get_evidence", return_value=None), patch("assistant.realtime.manager.cache.put_evidence") as cached, patch("assistant.realtime.manager.get_provider", return_value=serp), patch("assistant.realtime.manager.BingLibraryProvider", return_value=ddg), patch("assistant.realtime.manager.DuckDuckGoProvider", return_value=ddg), patch("assistant.realtime.manager.config.REALTIME_EXTRACT", extract):
            result = manager.lookup(QUESTION)
        return result, serp, ddg, manager, cached

    def test_good_primary_skips_fallback_and_extraction(self):
        result, serp, ddg, manager, cached = self.run_lookup(response("serpapi", SearchStatus.SUCCESS, [GOOD]), response("duckduckgo", SearchStatus.NO_RESULTS), True)
        self.assertEqual((result.status, result.provider), (RealtimeStatus.SUCCESS, "serpapi"))
        serp.search.assert_called_once()
        ddg.search.assert_not_called()
        manager._extractor.extract.assert_not_called()
        cached.assert_called_once()
        payload = json.loads(result.context.split("\n", 1)[1])
        self.assertEqual(payload["original_question"], QUESTION)
        self.assertEqual(len(payload["evidence"]), 1)

    def test_all_primary_failure_states_trigger_validated_fallback(self):
        for status in (SearchStatus.NO_RESULTS, SearchStatus.TIMEOUT, SearchStatus.PARSE_ERROR, SearchStatus.PROVIDER_ERROR, SearchStatus.BLOCKED, SearchStatus.INVALID_RESPONSE, SearchStatus.SUCCESS):
            with self.subTest(status=status):
                result, _, ddg, _, _ = self.run_lookup(response("serpapi", status, [WRONG] if status == SearchStatus.SUCCESS else []), response("duckduckgo", SearchStatus.SUCCESS, [GOOD]))
                self.assertEqual((result.status, result.provider), (RealtimeStatus.SUCCESS, "duckduckgo"))
                self.assertEqual(ddg.search.call_args.args, ("Sigma movie collection box office",))

    def test_genuine_empty_not_found_and_max_two_ddg_queries(self):
        result, _, ddg, _, cached = self.run_lookup(response("serpapi", SearchStatus.NO_RESULTS), response("duckduckgo", SearchStatus.NO_RESULTS))
        self.assertEqual(result.status, RealtimeStatus.NOT_FOUND)
        self.assertEqual(ddg.search.call_count, 2)
        self.assertEqual(ddg.search.call_args.args, ("Sigma movie collection box office",))
        cached.assert_not_called()

    def test_provider_error_blocked_not_false_not_found(self):
        result, _, _, _, cached = self.run_lookup(response("serpapi", SearchStatus.PROVIDER_ERROR), response("duckduckgo", SearchStatus.BLOCKED))
        self.assertEqual(result.status, RealtimeStatus.SEARCH_UNAVAILABLE)
        cached.assert_not_called()

    def test_unrelated_ddg_rejected(self):
        result, _, ddg, _, cached = self.run_lookup(response("serpapi", SearchStatus.NO_RESULTS), response("duckduckgo", SearchStatus.SUCCESS, [WRONG]))
        self.assertEqual(result.status, RealtimeStatus.NOT_FOUND)
        self.assertEqual(ddg.search.call_count, 2)
        cached.assert_not_called()

    def test_adaptive_extraction_stops_after_first_sufficient_page(self):
        weak = SearchResult(GOOD.title, GOOD.url, "Sigma movie box office collection figures.", GOOD.source, GOOD.published_at)
        manager = RealTimeManager()
        manager._extractor = Mock()
        manager._extractor.extract.return_value = GOOD.snippet
        serp = Mock(name="serp")
        serp.name = "serpapi"
        serp.search.return_value = response("serpapi", SearchStatus.SUCCESS, [weak, SearchResult(weak.title, "https://other.example/movie", "Sigma movie collection details.", "other.example", weak.published_at)])
        with patch("assistant.realtime.manager.local_now", return_value=NOW), patch("assistant.realtime.manager.cache.get_evidence", return_value=None), patch("assistant.realtime.manager.cache.put_evidence"), patch("assistant.realtime.manager.get_provider", return_value=serp), patch("assistant.realtime.manager.DuckDuckGoProvider") as ddg, patch("assistant.realtime.manager.config.REALTIME_EXTRACT", True):
            outcome = manager.lookup(QUESTION)
        self.assertEqual(outcome.status, RealtimeStatus.SUCCESS)
        manager._extractor.extract.assert_called_once()
        ddg.assert_not_called()

    def test_shared_deadline_bounds_whole_fallback_path(self):
        provider = Mock()
        provider.name = "serpapi"
        release = threading.Event()
        provider.search.side_effect = lambda *args, **kwargs: release.wait(1)
        start = time.monotonic()
        try:
            with patch("assistant.realtime.manager.SEARCH_DEADLINE_S", .04), patch("assistant.realtime.manager.cache.get_evidence", return_value=None), patch("assistant.realtime.manager.get_provider", return_value=provider):
                outcome = RealTimeManager().lookup(QUESTION)
            self.assertEqual(outcome.status, RealtimeStatus.SEARCH_UNAVAILABLE)
            self.assertLess(time.monotonic()-start, .5)
        finally:
            release.set()

    def test_download_once_and_parse_same_html(self):
        extractor = SourceExtractor()
        with patch.object(extractor, "_fetch", return_value="<html>article</html>") as fetch, patch.object(extractor, "_via_trafilatura", return_value="") as primary, patch.object(extractor, "_via_readability", return_value="article text"):
            self.assertEqual(extractor.extract("https://example.com"), "article text")
            fetch.assert_called_once()
            primary.assert_called_once_with("<html>article</html>")

    def test_deadline_returns_without_waiting_for_worker(self):
        release, slots = threading.Event(), threading.BoundedSemaphore(1)
        start = time.monotonic()
        try:
            with self.assertRaises(TimeoutError):
                _bounded_call(lambda: release.wait(2), .03, slots)
            self.assertLess(time.monotonic() - start, .5)
            with self.assertRaises(TimeoutError):
                _bounded_call(lambda: "other", .03, slots)
        finally:
            release.set()

class ProviderTests(unittest.TestCase):
    def test_ddg_challenge_empty_and_unrecognized_parser_states(self):
        for status, body, expected in ((202, "<form id='challenge-form'></form>", SearchStatus.BLOCKED), (200, "<div class='no-results'>No results found</div>", SearchStatus.NO_RESULTS), (200, "<html>unknown layout</html>", SearchStatus.PARSE_ERROR), (200, "<div class='anomaly-modal'>Challenge</div>", SearchStatus.BLOCKED)):
            with self.subTest(status=status, body=body), patch("assistant.realtime.providers.requests.get", return_value=SimpleNamespace(status_code=status, text=body)):
                self.assertEqual(DuckDuckGoProvider()._via_html("Sigma").status, expected)

    def test_ddg_empty_library_tries_html(self):
        provider = DuckDuckGoProvider()
        with patch.object(provider, "_via_lib", return_value=response("duckduckgo", SearchStatus.NO_RESULTS)), patch.object(provider, "_via_html", return_value=response("duckduckgo", SearchStatus.NO_RESULTS)) as html:
            self.assertEqual(provider.search("Sigma").status, SearchStatus.NO_RESULTS)
        html.assert_called_once()

    def test_serpapi_json_empty_malformed_and_api_error(self):
        for data, expected in (({"organic_results": []}, SearchStatus.NO_RESULTS), ({"error": "Google hasn't returned any results for this query."}, SearchStatus.NO_RESULTS), ({"error": "Invalid API key"}, SearchStatus.PROVIDER_ERROR), ([], SearchStatus.INVALID_RESPONSE), ({"organic_results": "bad"}, SearchStatus.PARSE_ERROR), ({}, SearchStatus.INVALID_RESPONSE)):
            with self.subTest(data=data), patch("assistant.realtime.providers.config.SERPAPI_KEY", "mock-key"), patch("assistant.realtime.providers.requests.get", return_value=SimpleNamespace(status_code=200, json=lambda: data)):
                self.assertEqual(SerpAPIProvider().search("Sigma").status, expected)

    def test_serpapi_timeout_invalid_json_and_bounded_result_count(self):
        import requests
        with patch("assistant.realtime.providers.config.SERPAPI_KEY", "mock-key"), patch("assistant.realtime.providers.requests.get", side_effect=requests.Timeout()):
            self.assertEqual(SerpAPIProvider().search("Sigma").status, SearchStatus.TIMEOUT)
        http = Mock(status_code=200)
        http.json.side_effect = ValueError("invalid")
        with patch("assistant.realtime.providers.config.SERPAPI_KEY", "mock-key"), patch("assistant.realtime.providers.requests.get", return_value=http):
            self.assertEqual(SerpAPIProvider().search("Sigma").status, SearchStatus.PARSE_ERROR)
        http.json.side_effect = None
        http.json.return_value = {"organic_results": [{"title": GOOD.title, "link": GOOD.url, "snippet": GOOD.snippet} for _ in range(20)]}
        with patch("assistant.realtime.providers.config.SERPAPI_KEY", "mock-key"), patch("assistant.realtime.providers.requests.get", return_value=http):
            self.assertLessEqual(len(SerpAPIProvider().search("Sigma").results), 5)

class CacheTests(unittest.TestCase):
    def test_legacy_cache_ignored_and_only_usable_success_cached(self):
        intent = understand(QUESTION, NOW)
        with tempfile.TemporaryDirectory() as directory, patch("assistant.realtime.cache.config.REALTIME_CACHE_DIR", directory):
            cache.put_cached(intent.cache_key(), "news", "old unsupported context")
            self.assertIsNone(cache.get_evidence(intent.cache_key(), "news", 1800))
            cache.put_evidence(intent.cache_key(), "news", "serpapi", [assess(WRONG, intent, NOW)])
            self.assertIsNone(cache.get_evidence(intent.cache_key(), "news", 1800))
            cache.put_evidence(intent.cache_key(), "news", "serpapi", [assess(GOOD, intent, NOW)])
            self.assertEqual(cache.get_evidence(intent.cache_key(), "news", 1800)["status"], "SUCCESS")
            with patch("assistant.realtime.cache.time.time", return_value=time.time()+1900):
                self.assertIsNone(cache.get_evidence(intent.cache_key(), "news", 1800))

    def test_old_wrong_entity_cache_revalidated_not_used(self):
        from dataclasses import asdict
        record = {"provider": "serpapi", "evidence": [{"result": asdict(WRONG)}]}
        provider = Mock()
        provider.name = "serpapi"
        provider.search.return_value = response("serpapi", SearchStatus.SUCCESS, [GOOD])
        with patch("assistant.realtime.manager.local_now", return_value=NOW), patch("assistant.realtime.manager.cache.get_evidence", return_value=record), patch("assistant.realtime.manager.cache.put_evidence"), patch("assistant.realtime.manager.get_provider", return_value=provider):
            outcome = RealTimeManager().lookup(QUESTION)
        self.assertEqual(outcome.status, RealtimeStatus.SUCCESS)
        self.assertFalse(outcome.cached)
        provider.search.assert_called_once()

class GeminiBoundaryTests(unittest.TestCase):
    def test_unexpected_lookup_failure_still_returns_unavailable(self):
        from assistant.llm.gemini import GeminiClient
        client = GeminiClient.__new__(GeminiClient)
        client.realtime, client._client = RealTimeManager(), Mock()
        with patch.object(client.realtime, "lookup", side_effect=ValueError("bad payload")):
            replies = list(client.stream(QUESTION))
        self.assertEqual(len(replies), 1)
        self.assertTrue(replies[0])
        client._client.models.generate_content_stream.assert_not_called()

    def test_missing_realtime_evidence_never_calls_model(self):
        from assistant.llm.gemini import GeminiClient
        for status in (RealtimeStatus.NOT_FOUND, RealtimeStatus.SEARCH_UNAVAILABLE):
            client = GeminiClient.__new__(GeminiClient)
            client.realtime, client._client = Mock(), Mock()
            client.realtime.needs_realtime.return_value = True
            outcome = RealtimeOutcome("test", understand(QUESTION, NOW), status)
            client.realtime.lookup.return_value = outcome
            self.assertEqual(list(client.stream(QUESTION)), [outcome.failure_reply()])
            client._client.models.generate_content_stream.assert_not_called()

    def test_model_invented_number_uses_evidence_wording(self):
        from assistant.llm.gemini import GeminiClient
        client = GeminiClient.__new__(GeminiClient)
        client.model, client.realtime, client._client = "test-model", Mock(), Mock()
        client._build_prompt, client._remember_current_speaker = Mock(return_value="evidence prompt"), Mock()
        client.realtime.needs_realtime.return_value = True
        evidence = [assess(GOOD, understand(QUESTION, NOW), NOW)]
        outcome = RealtimeOutcome("test", understand(QUESTION, NOW), RealtimeStatus.SUCCESS, evidence=evidence, context="validated")
        client.realtime.lookup.return_value = outcome
        client._client.models.generate_content_stream.return_value = [SimpleNamespace(text="Sigma collected ₹300 crore worldwide.")]
        self.assertEqual(list(client.stream(QUESTION)), [outcome.evidence_reply()])

if __name__ == "__main__":
    unittest.main()
