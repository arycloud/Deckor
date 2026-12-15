from __future__ import annotations

import re

import httpx

_DOC_ID_RE = re.compile(r"/document/d/([a-zA-Z0-9_-]+)")


def _extract_doc_id(url: str) -> str | None:
    m = _DOC_ID_RE.search(url)
    return m.group(1) if m else None


def fetch_gdoc_text(url: str) -> str:
    """Fetch a publicly-shared Google Doc and return its plain-text content."""
    doc_id = _extract_doc_id(url)
    if not doc_id:
        raise ValueError(f"Cannot extract Google Doc ID from URL: {url}")

    export_url = (
        f"https://docs.google.com/document/d/{doc_id}/export?format=txt"
    )

    with httpx.Client(
        follow_redirects=True,
        timeout=httpx.Timeout(30.0, read=60.0),
    ) as client:
        resp = client.get(export_url)

    if resp.status_code == 401:
        raise PermissionError(
            f"Google Doc is not publicly accessible (HTTP 401).\n"
            f"  Open the doc → Share → change to 'Anyone with the link' (Viewer).\n"
            f"  Doc: {url}"
        )
    if resp.status_code == 403:
        raise PermissionError(
            f"Access denied to Google Doc (HTTP 403) — check sharing settings.\n"
            f"  Doc: {url}"
        )
    resp.raise_for_status()

    text = resp.text.strip()
    if not text:
        raise RuntimeError(
            f"Google Doc returned empty content — check sharing settings: {url}"
        )
    return text
