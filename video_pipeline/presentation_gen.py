from __future__ import annotations

import random
import re
import time
import unicodedata
from pathlib import Path

import httpx

GAMMA_BASE = "https://public-api.gamma.app/v1.0"

# ── generation defaults (mirrors legacy presentation_generation.py) ────────────
_DEFAULT_NUM_CARDS      = 10
_DEFAULT_TEXT_AMOUNT    = "detailed"
_DEFAULT_TEXT_TONE      = "professional, educational"
_DEFAULT_TEXT_AUDIENCE  = "students and professionals"
_DEFAULT_IMAGE_SOURCE   = "aiGenerated"
_DEFAULT_IMAGE_MODEL    = "flux-1-pro"
_DEFAULT_IMAGE_STYLE    = "photorealistic, modern"

# ── retry / polling config (mirrors legacy) ────────────────────────────────────
_POLL_INTERVAL         = 10    # seconds between status checks
_MAX_POLL              = 60    # max poll attempts → 10 min
_API_RETRY_ATTEMPTS    = 5
_API_RETRY_BASE_DELAY  = 2.0   # seconds
_API_RETRY_MAX_DELAY   = 60.0  # seconds

# ── content limits ─────────────────────────────────────────────────────────────
_MAX_CONTENT_LENGTH    = 350_000  # ~87,500 tokens (leaving buffer)

_MARKER_RE = re.compile(r"\[slide:\s*\d+\]", re.IGNORECASE)

_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


# ── helpers ────────────────────────────────────────────────────────────────────

def _retry_delay(attempt: int) -> float:
    """Bounded exponential backoff with jitter (mirrors legacy _retry_delay)."""
    exp_delay = _API_RETRY_BASE_DELAY * (2 ** max(0, attempt - 1))
    jitter = random.uniform(0, 0.5)
    return min(_API_RETRY_MAX_DELAY, exp_delay + jitter)


def _sanitize(text: str) -> str:
    """Remove PDF-extraction artifacts and control chars that cause Gamma 422 errors."""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\x00", "").replace("�", "")
    text = re.sub(r"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    # remove isolated single-char lines (vertical sidebar/watermark artifacts)
    text = re.sub(r"(?m)^\s*[A-Za-z]\s*$", "", text)
    # remove single artifact letter glued to end of word before newline
    text = re.sub(r"(?<=[a-z])[A-Z](?=\n)", "", text)
    # remove single uppercase letters injected mid-word from vertical sidebars
    text = re.sub(r"(?<=[a-z])[A-Z](?=[a-z])", "", text)
    # collapse runs of non-alphanumeric garbage
    text = re.sub(r"[^\w\s.,;:!?()\-'\"/@#%&+=<>|\[\]{}]{5,}", " ", text)
    text = re.sub(r"[ \t]{3,}", "  ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _truncate(text: str) -> str:
    """Truncate content to the Gamma API safe limit."""
    if len(text) > _MAX_CONTENT_LENGTH:
        return text[:_MAX_CONTENT_LENGTH] + "\n\n[Content truncated due to length...]"
    return text


def _build_payload(
    input_text: str,
    title: str,
    num_cards: int,
    lang: str,
    image_source: str = _DEFAULT_IMAGE_SOURCE,
    extra_instructions: str = "",
    image_style: str = _DEFAULT_IMAGE_STYLE,
) -> dict:
    image_opts: dict = {"source": image_source}
    if image_source == "aiGenerated":
        image_opts["model"] = _DEFAULT_IMAGE_MODEL
        image_opts["style"] = image_style

    base_instructions = (
        "Create an engaging, visually clean presentation. "
        "IMPORTANT LAYOUT RULES: "
        "Use a maximum of 3 key points per slide — never 4 or more items in a grid. "
        "Keep all text well within the slide boundaries; never let content overflow or get cut off. "
        "Each bullet or point must be short (one line maximum). "
        "Prefer large clear text over dense packed content. "
        "This presentation will be displayed as a video, so readability at a glance is critical. "
        f"Document title: {title}"
    )
    instructions = base_instructions + (" " + extra_instructions if extra_instructions else "")

    return {
        "inputText":              input_text,
        "textMode":               "generate",
        "format":                 "presentation",
        "numCards":               num_cards,
        "cardSplit":              "auto",
        "additionalInstructions": instructions,
        "exportAs": "pdf",
        "textOptions": {
            "amount":   _DEFAULT_TEXT_AMOUNT,
            "tone":     _DEFAULT_TEXT_TONE,
            "audience": _DEFAULT_TEXT_AUDIENCE,
            "language": lang,
        },
        "imageOptions": image_opts,
        "cardOptions": {
            "dimensions": "16x9",
            "headerFooter": {
                "topRight":         {"type": "image", "source": "themeLogo", "size": "sm"},
                "bottomRight":      {"type": "cardNumber"},
                "hideFromFirstCard": True,
                "hideFromLastCard":  False,
            },
        },
        "sharingOptions": {
            "workspaceAccess": "view",
            "externalAccess":  "noAccess",
        },
    }


def _create_generation(client: httpx.Client, api_key: str, payload: dict) -> str:
    """POST to /generations and return the generation ID.

    Retries up to _API_RETRY_ATTEMPTS times on rate-limit and server errors
    using exponential backoff with jitter (mirrors legacy retry logic).
    """
    url     = f"{GAMMA_BASE}/generations"
    headers = {"X-API-KEY": api_key, "Content-Type": "application/json"}

    for attempt in range(1, _API_RETRY_ATTEMPTS + 1):
        try:
            resp = client.post(url, headers=headers, json=payload, timeout=60)

            if resp.status_code in _RETRYABLE_STATUS:
                if attempt >= _API_RETRY_ATTEMPTS:
                    raise RuntimeError(
                        f"Gamma API returned {resp.status_code} after {_API_RETRY_ATTEMPTS} attempts: "
                        f"{resp.text[:400]}"
                    )
                delay = _retry_delay(attempt)
                time.sleep(delay)
                continue

            if not resp.is_success:
                raise RuntimeError(f"Gamma API error {resp.status_code}: {resp.text[:400]}")

            data   = resp.json()
            gen_id = data.get("generationId") or data.get("id")
            if not gen_id:
                raise RuntimeError(f"Gamma API returned no generation ID: {data}")
            return gen_id

        except httpx.TimeoutException:
            if attempt >= _API_RETRY_ATTEMPTS:
                raise RuntimeError(
                    f"Gamma API timed out after {_API_RETRY_ATTEMPTS} attempts"
                )
            time.sleep(_retry_delay(attempt))

    raise RuntimeError("Gamma API: all retry attempts exhausted")


def _poll_until_done(client: httpx.Client, api_key: str, gen_id: str) -> dict:
    """Poll GET /generations/{id} until status is completed or failed.

    Failed status-checks are retried (up to _MAX_POLL total attempts),
    mirroring the legacy wait_for_completion behaviour.
    """
    headers = {"X-API-KEY": api_key, "accept": "application/json"}

    for attempt in range(_MAX_POLL):
        try:
            resp = client.get(
                f"{GAMMA_BASE}/generations/{gen_id}",
                headers=headers,
                timeout=30,
            )
            if not resp.is_success:
                time.sleep(_POLL_INTERVAL)
                continue
            data  = resp.json()
            state = (
                data.get("status")
                or data.get("state")
                or data.get("generationStatus", "")
            ).lower()

            if state in ("completed", "complete", "done", "succeeded", "success"):
                return data
            if state in ("failed", "error", "cancelled"):
                raise RuntimeError(f"Gamma generation failed: {data.get('error', state)}")

        except httpx.RequestError:
            pass  # network hiccup — retry next poll

        time.sleep(_POLL_INTERVAL)

    raise TimeoutError(
        f"Gamma generation timed out after {_MAX_POLL * _POLL_INTERVAL}s (ID: {gen_id})"
    )


def _download_pdf(client: httpx.Client, url: str, out_path: Path) -> None:
    """Stream-download the export PDF from Gamma."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with client.stream("GET", url, timeout=httpx.Timeout(30.0, read=300.0)) as resp:
        resp.raise_for_status()
        with open(out_path, "wb") as fh:
            for chunk in resp.iter_bytes(8192):
                fh.write(chunk)
    if out_path.stat().st_size == 0:
        raise RuntimeError("Gamma exported an empty PDF")


# ── public API ─────────────────────────────────────────────────────────────────

def generate_presentation(
    script_path: Path,
    out_dir: Path,
    gamma_api_key: str,
    num_cards: int | None = None,
    lang: str = "en",
    image_source: str = _DEFAULT_IMAGE_SOURCE,
    extra_instructions: str = "",
    image_style: str = _DEFAULT_IMAGE_STYLE,
) -> Path:
    """Generate a presentation PDF from a narration script via the Gamma API.

    Slide-count hint defaults to the number of [slide: N] markers in the script
    (or _DEFAULT_NUM_CARDS when no markers exist).
    Returns path to the downloaded PDF (out_dir / "source.pdf").
    """
    if not gamma_api_key:
        raise PermissionError("GAMMA_API_KEY is not set — add it to your .env file")

    script_text = script_path.read_text(encoding="utf-8")
    clean_text  = _truncate(_sanitize(script_text))
    if not clean_text:
        raise ValueError("Script is empty after sanitization")

    if num_cards is None:
        marker_count = len(_MARKER_RE.findall(script_text))
        num_cards = marker_count if marker_count > 0 else _DEFAULT_NUM_CARDS

    title   = script_path.stem
    payload = _build_payload(clean_text, title, num_cards, lang, image_source, extra_instructions, image_style)

    with httpx.Client(timeout=httpx.Timeout(60.0, read=300.0)) as client:
        gen_id = _create_generation(client, gamma_api_key, payload)
        result = _poll_until_done(client, gamma_api_key, gen_id)

        export_url = (
            result.get("exportUrl")
            or result.get("pdfUrl")
            or result.get("downloadUrl")
        )
        if not export_url:
            raise RuntimeError(
                f"Gamma generation completed but returned no exportUrl: {result}"
            )

        out_path = out_dir / "source.pdf"
        _download_pdf(client, export_url, out_path)

    return out_path


def generate_presentation_from_text(
    input_text: str,
    title: str,
    out_dir: Path,
    gamma_api_key: str,
    num_cards: int = _DEFAULT_NUM_CARDS,
    lang: str = "en",
    image_source: str = _DEFAULT_IMAGE_SOURCE,
    extra_instructions: str = "",
) -> Path:
    """Generate a presentation PDF directly from raw text (no script file needed).

    Used by the batch pipeline where content comes from structured data
    (e.g. Excel rows) rather than a pre-written script file.
    Returns path to the downloaded PDF (out_dir / "source.pdf").
    """
    if not gamma_api_key:
        raise PermissionError("GAMMA_API_KEY is not set — add it to your .env file")

    clean_text = _truncate(_sanitize(input_text))
    if not clean_text:
        raise ValueError("Input text is empty after sanitization")

    payload = _build_payload(clean_text, title, num_cards, lang, image_source, extra_instructions)

    with httpx.Client(timeout=httpx.Timeout(60.0, read=300.0)) as client:
        gen_id = _create_generation(client, gamma_api_key, payload)
        result = _poll_until_done(client, gamma_api_key, gen_id)

        export_url = (
            result.get("exportUrl")
            or result.get("pdfUrl")
            or result.get("downloadUrl")
        )
        if not export_url:
            raise RuntimeError(
                f"Gamma generation completed but returned no exportUrl: {result}"
            )

        out_path = out_dir / "source.pdf"
        _download_pdf(client, export_url, out_path)

    return out_path
