"""Pipeline A, step 1 — Crawl.

Visit the public pages of a single website (same domain only) and collect the
visible text. Uses requests + BeautifulSoup, which is enough for most sites.

For JavaScript-heavy sites that render content client-side, swap in the optional
Playwright fetcher described in the README — the rest of the pipeline is unchanged.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Iterable, List, Set
from urllib.parse import urldefrag, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .config import settings

# Tags whose text is noise, not content.
_STRIP_TAGS = ("script", "style", "nav", "footer", "header", "noscript", "svg", "form")


@dataclass
class Page:
    url: str
    title: str
    text: str


def _same_domain(seed: str, candidate: str) -> bool:
    return urlparse(seed).netloc == urlparse(candidate).netloc


def _clean(url: str) -> str:
    """Drop the #fragment so we do not crawl the same page many times."""
    return urldefrag(url)[0]


def _extract(html: str) -> tuple[str, str, List[str]]:
    """Return (title, visible_text, links) from a page's HTML."""
    soup = BeautifulSoup(html, "lxml")

    for tag in soup(_STRIP_TAGS):
        tag.decompose()

    title = (soup.title.string or "").strip() if soup.title else ""

    # get_text with a separator keeps word boundaries; collapse whitespace.
    raw = soup.get_text(separator=" ")
    text = " ".join(raw.split())

    links = [a.get("href") for a in soup.find_all("a", href=True)]
    return title, text, links


def crawl(base_url: str, max_pages: int | None = None) -> List[Page]:
    """Breadth-first crawl of one site. Returns a list of Page objects.

    Only follows links on the same domain, respects a polite delay between
    requests, and stops at ``max_pages``.
    """
    max_pages = max_pages or settings.max_pages
    base_url = _clean(base_url)

    session = requests.Session()
    session.headers["User-Agent"] = settings.user_agent

    seen: Set[str] = set()
    queue: deque[str] = deque([base_url])
    pages: List[Page] = []

    while queue and len(pages) < max_pages:
        url = queue.popleft()
        if url in seen:
            continue
        seen.add(url)

        try:
            resp = session.get(url, timeout=settings.crawl_timeout)
        except requests.RequestException:
            continue

        content_type = resp.headers.get("content-type", "")
        if resp.status_code != 200 or "text/html" not in content_type:
            continue

        title, text, links = _extract(resp.text)
        if text:
            pages.append(Page(url=url, title=title or url, text=text))

        for href in links:
            nxt = _clean(urljoin(url, href))
            if nxt not in seen and _same_domain(base_url, nxt) and nxt.startswith("http"):
                queue.append(nxt)

        time.sleep(settings.request_delay)

    return pages


def crawl_iter(base_url: str, max_pages: int | None = None) -> Iterable[Page]:
    """Generator variant, useful for progress reporting on large sites."""
    yield from crawl(base_url, max_pages)
