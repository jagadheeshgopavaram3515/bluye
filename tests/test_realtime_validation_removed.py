import sys
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from assistant.realtime.manager import RealTimeManager, RealtimeStatus
from assistant.realtime.providers import SearchResult, SearchResponse, SearchStatus


def test_mismatched_results_reach_context_without_validation():
    provider = Mock(name="provider")
    provider.name = "serpapi"
    rows = [SearchResult("Hanuman Ansh Box Office", "https://jansatta.com/movie", "Hanuman Ansh earned Rs 200 crore.", "jansatta.com")]
    provider.search.return_value = SearchResponse("serpapi", "query", SearchStatus.SUCCESS, rows)
    with patch("assistant.realtime.manager.cache.get_evidence", return_value=None), patch("assistant.realtime.manager.cache.put_evidence"), patch("assistant.realtime.manager.get_provider", return_value=provider), patch("assistant.realtime.validation.validate", side_effect=AssertionError("validator invoked")), patch("assistant.realtime.validation.assess", side_effect=AssertionError("assess invoked")):
        outcome = RealTimeManager().lookup("Hanuman Hunch movie collection box office")
    assert outcome.status == RealtimeStatus.SUCCESS
    assert outcome.evidence[0].result == rows[0]
    assert "Hanuman Ansh" in outcome.context
    assert outcome.attempts[0]["rejected"] == []


def test_extraction_failure_does_not_discard_provider_results():
    provider = Mock()
    provider.name = "serpapi"
    provider.search.return_value = SearchResponse("serpapi", "query", SearchStatus.SUCCESS, [SearchResult("Movie", "https://example.com/movie", "", "example.com")])
    manager = RealTimeManager()
    manager._extractor = Mock()
    manager._extractor.extract.side_effect = RuntimeError("unavailable")
    with patch("assistant.realtime.manager.cache.get_evidence", return_value=None), patch("assistant.realtime.manager.cache.put_evidence"), patch("assistant.realtime.manager.get_provider", return_value=provider), patch("assistant.realtime.manager.config.REALTIME_EXTRACT", True):
        outcome = manager.lookup("Hanuman Hunch movie collection box office")
    assert outcome.status == RealtimeStatus.SUCCESS
    assert len(outcome.evidence) == 1


def test_provider_failures_remain_unavailable():
    provider = Mock()
    provider.name = "serpapi"
    provider.search.return_value = SearchResponse("serpapi", "query", SearchStatus.TIMEOUT)
    bing, ddg = Mock(), Mock()
    bing.name, ddg.name = "bing_library", "duckduckgo_html"
    bing.search.return_value = SearchResponse(bing.name, "query", SearchStatus.NO_RESULTS)
    ddg.search.return_value = SearchResponse(ddg.name, "query", SearchStatus.BLOCKED)
    with patch("assistant.realtime.manager.cache.get_evidence", return_value=None), patch("assistant.realtime.manager.get_provider", return_value=provider), patch("assistant.realtime.manager.BingLibraryProvider", return_value=bing), patch("assistant.realtime.manager.DuckDuckGoProvider", return_value=ddg):
        outcome = RealTimeManager().lookup("iPhone 17 Pro cost Indian rupees")
    assert outcome.status == RealtimeStatus.SEARCH_UNAVAILABLE
