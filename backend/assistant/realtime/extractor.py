"""
Step 4 — SourceExtractor.

Given a result URL, fetch the page and return clean, visible article text with
navigation, ads and boilerplate removed. We deliberately use main-content
extractors rather than raw scraping:

    1. trafilatura       (best boilerplate removal, if installed)
    2. readability-lxml  (Arc90 readability port, if installed)
    3. BeautifulSoup     (helper-only fallback: drop script/style/nav/footer/aside)

Each page is fetched once with a short timeout; failures return "" so a single
bad URL never blocks the briefing.
"""
from __future__ import annotations

import re

from assistant import config
from assistant.core.log import get

log = get("realtime")

_WS_RE = re.compile(r"\s+")
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; BluyeBot/1.0; +realtime)"}
# Tags that are never article content.
_STRIP_TAGS = ("script", "style", "nav", "footer", "header", "aside", "form",
               "noscript", "iframe", "svg", "button")


class SourceExtractor:
    def extract(self, url: str, timeout=None) -> str:
        """Return cleaned main-content text for a URL (capped), or ""."""
        if not url:
            return ""
        html = self._fetch(url) if timeout is None else self._fetch(url, timeout)
        if not html:
            return ""
        text = self._via_trafilatura(html)
        if not text:
            text = self._via_readability(html) or self._via_bs4(html)
        text = _WS_RE.sub(" ", text or "").strip()
        if len(text) > config.REALTIME_EXTRACT_MAX_CHARS:
            # Keep dated measurement context that otherwise falls below the cap.
            # These are source dates, never a timestamp fabricated at retrieval.
            from assistant.realtime.query import DATE
            dates = list(DATE.finditer(text))[:3]
            tail = " ".join(text[max(0, d.start()-70):min(len(text), d.end()+100)] for d in dates)
            limit = max(200, config.REALTIME_EXTRACT_MAX_CHARS-len(tail)-30)
            text = text[:limit].rsplit(" ", 1)[0] + "… Source date context: " + tail
        return text

    # -- fetch ---------------------------------------------------------------
    def _fetch(self, url: str, timeout=None) -> str:
        try:
            import requests
            resp = requests.get(url, headers=_HEADERS,
                                timeout=min(config.REALTIME_FETCH_TIMEOUT_S, timeout) if timeout is not None else config.REALTIME_FETCH_TIMEOUT_S)
            resp.raise_for_status()
            ctype = resp.headers.get("Content-Type", "")
            if "html" not in ctype and ctype:
                return ""
            return resp.text or ""
        except Exception as e:
            log.debug("[REALTIME] fetch failed %s: %s", url, e)
            return ""

    # -- extractors (most → least capable) -----------------------------------
    def _via_trafilatura(self, html: str) -> str:
        try:
            import trafilatura  # type: ignore
            return trafilatura.extract(
                html, include_comments=False, include_tables=True) or ""
        except Exception as e:
            log.debug("[REALTIME] trafilatura unavailable/failed: %s", e)
            return ""

    def _via_readability(self, html: str) -> str:
        try:
            from readability import Document  # type: ignore
            from bs4 import BeautifulSoup
            summary_html = Document(html).summary(html_partial=True)
            return BeautifulSoup(summary_html, "html.parser").get_text(" ", strip=True)
        except Exception as e:
            log.debug("[REALTIME] readability unavailable/failed: %s", e)
            return ""

    def _via_bs4(self, html: str) -> str:
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(_STRIP_TAGS):
                tag.decompose()
            main = soup.find("article") or soup.find("main") or soup.body or soup
            # Paragraph text only — drops most menu/ad fragments.
            paras = [p.get_text(" ", strip=True) for p in main.find_all("p")]
            text = " ".join(p for p in paras if len(p) > 40)
            return text or main.get_text(" ", strip=True)
        except Exception as e:
            log.debug("[REALTIME] bs4 extract failed: %s", e)
            return ""
