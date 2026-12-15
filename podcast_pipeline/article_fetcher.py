from __future__ import annotations

from dataclasses import dataclass

import httpx
import trafilatura


@dataclass
class FetchedArticle:
    url: str
    title: str
    text: str      # clean body text
    author: str
    raw_html: str


def fetch_article(url: str) -> FetchedArticle:
    """Fetch a public article URL and extract its title + body text.

    Uses trafilatura for extraction — handles most news, blog, and
    publication sites reliably. Falls back to a minimal httpx fetch
    if trafilatura's built-in downloader fails.
    """
    # trafilatura can fetch + extract in one call
    raw_html = trafilatura.fetch_url(url)

    if not raw_html:
        # fallback: raw httpx GET
        with httpx.Client(
            follow_redirects=True,
            timeout=httpx.Timeout(30.0, read=60.0),
            headers={"User-Agent": "Mozilla/5.0 (compatible; podcast-bot/1.0)"},
        ) as client:
            resp = client.get(url)
            resp.raise_for_status()
            raw_html = resp.text

    if not raw_html:
        raise RuntimeError(f"Failed to fetch article from: {url}")

    metadata = trafilatura.extract_metadata(raw_html, default_url=url)
    text = trafilatura.extract(
        raw_html,
        include_comments=False,
        include_tables=False,
        no_fallback=False,
    )

    if not text or len(text.strip()) < 100:
        raise RuntimeError(
            f"Could not extract article text from {url} — "
            "the page may be behind a paywall or require JavaScript."
        )

    title  = (metadata.title  if metadata and metadata.title  else "") or ""
    author = (metadata.author if metadata and metadata.author else "") or ""

    return FetchedArticle(
        url=url,
        title=title.strip(),
        text=text.strip(),
        author=author.strip(),
        raw_html=raw_html,
    )
