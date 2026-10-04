"""Bounded providers with explicit outcomes. SerpAPI is always primary."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
import time
from contextvars import ContextVar
from urllib.parse import urlparse, parse_qs, unquote

import requests
from assistant import config
from assistant.core.log import get

REQUEST_ID = ContextVar("realtime_request_id", default="")
log = get("realtime")


class SearchStatus(str, Enum):
    SUCCESS = "SUCCESS"
    NO_RESULTS = "NO_RESULTS"
    TIMEOUT = "TIMEOUT"
    BLOCKED = "BLOCKED"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    PARSE_ERROR = "PARSE_ERROR"
    INVALID_RESPONSE = "INVALID_RESPONSE"


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str
    source: str
    published_at: str = ""
    kind: str = "organic"
    observed_at: str = ""
    measurement_at: str = ""
    market_closed: bool = False

    @staticmethod
    def from_url(title, url, snippet, published_at="", kind="organic"):
        if not all(isinstance(v, str) for v in (title, url, snippet, published_at)):
            raise ValueError("invalid result fields")
        url = unquote(parse_qs(urlparse(url).query).get("uddg", [url])[0])
        host = urlparse(url).hostname or ""
        return SearchResult(title.strip(), url, snippet.strip(), host.removeprefix("www."), published_at, kind)


@dataclass
class SearchResponse:
    provider: str
    query: str
    status: SearchStatus
    results: list[SearchResult] = field(default_factory=list)
    reason: str = ""
    elapsed_ms: float = 0.0
    timings: dict = field(default_factory=dict)
    request_id: str = ""


class SearchProvider:
    name = "base"

    def search(self, query: str, timeout: float = 5.0) -> SearchResponse:
        raise NotImplementedError


def _http_status(response):
    if response.status_code in (202, 403, 429):
        return SearchStatus.BLOCKED
    if not 200 <= response.status_code < 300:
        return SearchStatus.PROVIDER_ERROR
    return None


class SerpAPIProvider(SearchProvider):
    name = "serpapi"

    @property
    def available(self):
        return bool(config.SERPAPI_KEY)

    def search(self, query, timeout=5.0):
        start = time.monotonic()
        outcome = SearchResponse(self.name, query, SearchStatus.PROVIDER_ERROR, request_id=REQUEST_ID.get())
        if not self.available:
            outcome.reason = "not_configured"
            return outcome
        try:
            response = requests.get("https://serpapi.com/search.json", params={
                "engine": "google", "q": query, "api_key": config.SERPAPI_KEY,
                "hl": config.REALTIME_HL, "gl": config.REALTIME_GL,
                "num": min(5, config.REALTIME_MAX_RESULTS),
            }, timeout=(min(2.0, timeout), max(.1, timeout)))
            outcome.timings["http_ms"] = round((time.monotonic()-start)*1000, 2)
            parse_start = time.monotonic()
            status = _http_status(response)
            if status:
                outcome.status, outcome.reason = status, "http_status"
                return outcome
            try:
                data = response.json()
            except ValueError:
                outcome.status, outcome.reason = SearchStatus.PARSE_ERROR, "invalid_json"
                return outcome
            if not isinstance(data, dict):
                outcome.status = SearchStatus.INVALID_RESPONSE
                return outcome
            if data.get("error"):
                # SerpAPI uses an error string for a genuine empty search too.
                message = str(data["error"]).casefold()
                outcome.status = SearchStatus.NO_RESULTS if "hasn't returned any results" in message or "no results" in message else SearchStatus.PROVIDER_ERROR
                outcome.reason = "api_error"
                return outcome
            try:
                results = self._parse(data)
            except (ValueError, TypeError, AttributeError):
                outcome.status, outcome.reason = SearchStatus.PARSE_ERROR, "invalid_result_schema"
                return outcome
            outcome.results = results[:min(5, config.REALTIME_MAX_RESULTS)]
            outcome.timings["parse_ms"] = round((time.monotonic()-parse_start)*1000, 2)
            recognized = any(k in data for k in ("organic_results", "news_results", "answer_box", "knowledge_graph", "search_information"))
            outcome.status = SearchStatus.SUCCESS if outcome.results else SearchStatus.NO_RESULTS if recognized else SearchStatus.INVALID_RESPONSE
        except requests.Timeout:
            outcome.status = SearchStatus.TIMEOUT
        except requests.RequestException:
            outcome.status = SearchStatus.PROVIDER_ERROR
        finally:
            outcome.elapsed_ms = round((time.monotonic()-start)*1000, 2)
        return outcome

    @staticmethod
    def _parse(data):
        results = []
        ab = data.get("answer_box") or {}
        if ab.get("type") == "finance_results" and isinstance(ab.get("price"), (float, int)) and isinstance(ab.get("stock"), str) and isinstance(ab.get("currency"), str):
            # Use the actual Google search URL supplied by SerpAPI as provenance.
            # Quote observation time and last market timestamp remain distinct.
            metadata = data.get("search_metadata") or {}
            source = metadata.get("google_url", "")
            if urlparse(source).hostname in ("www.google.com", "google.com"):
                market = ab.get("market") or {}
                snippet = f"{ab['stock']} stock price quoted at {ab['currency']} {ab['price']}. Market closed: {bool(market.get('closed'))}. Last market timestamp: {market.get('date', 'unknown')}."
                quote = SearchResult.from_url(f"{ab['stock']} {ab.get('exchange', '')} stock price", source, snippet, kind="finance_results")
                quote.observed_at = metadata.get("processed_at") or metadata.get("created_at") or ""
                quote.measurement_at = market.get("date", "")
                quote.market_closed = market.get("closed") is True
                results.append(quote)
        answer = ab.get("answer") or ab.get("snippet")
        if not answer and ab.get("link"):
            # Retain structured values only with a provider-supplied source URL.
            fields = ("stock", "symbol", "price", "currency", "temperature", "unit", "weather", "location", "date", "time", "updated")
            answer = " ".join(f"{key}: {ab[key]}" for key in fields if isinstance(ab.get(key), (str, int, float)))
        if answer and ab.get("link"):
            results.append(SearchResult.from_url(ab.get("title", "Quick answer"), ab.get("link", ""), answer, ab.get("date", ""), "answer_box"))
        kg = data.get("knowledge_graph") or {}
        if kg.get("description") and (kg.get("source") or {}).get("link"):
            results.append(SearchResult.from_url(kg.get("title", "Overview"), (kg.get("source") or {}).get("link", ""), kg["description"], kg.get("date", ""), "knowledge_graph"))
        for key in ("organic_results", "news_results"):
            rows = data.get(key) or []
            if not isinstance(rows, list):
                raise ValueError("invalid rows")
            for row in rows[:5]:
                if not isinstance(row, dict):
                    raise ValueError("invalid row")
                results.append(SearchResult.from_url(row.get("title", ""), row.get("link", ""), row.get("snippet", ""), row.get("date", ""), key))
        return results


class DuckDuckGoProvider(SearchProvider):
    name = "duckduckgo_html"

    def search(self, query, timeout=2.5):
        start = time.monotonic()
        outcome = self._via_html(query, timeout)
        outcome.request_id = REQUEST_ID.get()
        outcome.elapsed_ms = round((time.monotonic()-start)*1000, 2)
        return outcome

    def _via_lib(self, query, timeout=1.0):
        from duckduckgo_search import DDGS
        results = []
        with DDGS(timeout=timeout) as ddgs:
            for row in ddgs.text(query, backend="bing", max_results=min(5, config.REALTIME_MAX_RESULTS)):
                if not isinstance(row, dict):
                    return SearchResponse(self.name, query, SearchStatus.PARSE_ERROR)
                try:
                    results.append(SearchResult.from_url(row.get("title", ""), row.get("href", ""), row.get("body", "")))
                except ValueError:
                    return SearchResponse(self.name, query, SearchStatus.PARSE_ERROR)
        return SearchResponse(self.name, query, SearchStatus.SUCCESS if results else SearchStatus.NO_RESULTS, results)

    def _via_html(self, query, timeout=2.5):
        outcome = SearchResponse(self.name, query, SearchStatus.PROVIDER_ERROR)
        try:
            from bs4 import BeautifulSoup
            response = requests.get("https://html.duckduckgo.com/html/", params={"q": query}, headers={"User-Agent": "Mozilla/5.0 (compatible; BluyeBot/1.0)"}, timeout=(min(1.0, timeout), max(.1, timeout)))
            body = response.text.casefold()
            if response.status_code in (202, 403, 429) or any(s in body for s in ("challenge-form", "anomaly.js", "anomaly-modal", "captcha")):
                outcome.status, outcome.reason = SearchStatus.BLOCKED, "challenge"
                return outcome
            status = _http_status(response)
            if status:
                outcome.status = status
                return outcome
            soup = BeautifulSoup(response.text, "html.parser")
            results = []
            for row in soup.select("div.result")[:5]:
                link = row.select_one("a.result__a")
                snippet = row.select_one(".result__snippet")
                if link:
                    results.append(SearchResult.from_url(link.get_text(" ", strip=True), link.get("href", ""), snippet.get_text(" ", strip=True) if snippet else ""))
            outcome.results = results
            explicit_empty = bool(soup.select_one(".no-results")) or "no results found" in soup.get_text(" ", strip=True).casefold()
            outcome.status = SearchStatus.SUCCESS if results else SearchStatus.NO_RESULTS if explicit_empty else SearchStatus.PARSE_ERROR
            outcome.reason = "" if results or explicit_empty else "unrecognized_html"
        except requests.Timeout:
            outcome.status = SearchStatus.TIMEOUT
        except requests.RequestException:
            outcome.status = SearchStatus.PROVIDER_ERROR
        except (ValueError, TypeError, AttributeError):
            outcome.status = SearchStatus.PARSE_ERROR
        return outcome


class BingLibraryProvider(DuckDuckGoProvider):
    """The installed duckduckgo_search library's Bing backend, explicitly named."""
    name = "bing_library"

    def search(self, query, timeout=1.5):
        start = time.monotonic()
        try:
            outcome = self._via_lib(query, timeout)
        except Exception as exc:
            kind = type(exc).__name__.casefold()
            status = SearchStatus.TIMEOUT if "timeout" in kind else SearchStatus.BLOCKED if "ratelimit" in kind else SearchStatus.PROVIDER_ERROR
            outcome = SearchResponse(self.name, query, status, reason="library_failed")
        outcome.elapsed_ms = round((time.monotonic()-start)*1000, 2)
        outcome.request_id = REQUEST_ID.get()
        return outcome


def get_provider():
    """Realtime always tries SerpAPI before the manager's explicit DDG fallback."""
    return SerpAPIProvider()
