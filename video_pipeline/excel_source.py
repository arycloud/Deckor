from __future__ import annotations

import re
from pathlib import Path
from typing import TypedDict

import httpx

_GDRIVE_FILE_RE = re.compile(r"/file/d/([a-zA-Z0-9_-]+)")
_GDRIVE_OPEN_RE = re.compile(r"[?&]id=([a-zA-Z0-9_-]+)")
_RANGE_RE       = re.compile(r"(\d+):(\d+)\s*[–\-]\s*(\d+):(\d+)")

# ── campaign format (50-states) ───────────────────────────────────────────────

class CampaignRow(TypedDict):
    state:        str
    issues:       str
    solution:     str
    cta:          str
    platform:     str
    posting_date: str
    length_str:   str
    length_sec:   float
    tone:         str
    priority:     float


class SlideRow(TypedDict):
    slide:               int
    title:               str
    start_s:             float
    end_s:               float
    planned_duration_s:  float
    content:             str


class ExcelData(TypedDict):
    slides:                    list[SlideRow]
    presentation_url:          str | None
    total_planned_duration_s:  float
    has_timing:                bool   # True only when a real duration column was found


# ── helpers ───────────────────────────────────────────────────────────────────

def _parse_range(s: str) -> tuple[float, float]:
    """Parse 'M:SS – M:SS' → (start_seconds, end_seconds)."""
    m = _RANGE_RE.search(str(s).strip())
    if not m:
        return 0.0, 0.0
    start_s = int(m.group(1)) * 60 + int(m.group(2))
    end_s   = int(m.group(3)) * 60 + int(m.group(4))
    return float(start_s), float(end_s)


def _gdrive_file_id(url: str) -> str | None:
    m = _GDRIVE_FILE_RE.search(url)
    if m:
        return m.group(1)
    m = _GDRIVE_OPEN_RE.search(url)
    return m.group(1) if m else None


# ── public API ────────────────────────────────────────────────────────────────

def detect_excel_format(path: Path) -> str:
    """Return 'campaign' for 50-states marketing format, 'slides' for slide-by-slide.

    Scans ALL sheets (first 5 rows each) for a 'State Name' header cell,
    so workbooks where the campaign data is not on Sheet 1 are handled correctly.
    """
    try:
        import openpyxl
    except ImportError:
        raise ImportError("openpyxl is required for Excel input: pip install openpyxl")

    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=1, max_row=5, values_only=True):
            cells = [str(c or "").strip().lower() for c in row]
            joined = " ".join(cells)
            if "state name" in joined:
                return "campaign"
    return "slides"


def parse_campaign_excel(path: Path) -> list[CampaignRow]:
    """Parse the 50-states campaign Excel workbook.

    Expected layout (Sheet1):
      Row 1: title banner
      Row 2: (blank)
      Row 3: State Name | Local Issues | Al-Nafi Solution | CTA | Platform |
              Posting Date | Length | Tone | Priority Score
      Row 4+: data rows
    """
    try:
        import openpyxl
    except ImportError:
        raise ImportError("openpyxl is required for Excel input: pip install openpyxl")

    from video_pipeline.script_gen import parse_length

    wb  = openpyxl.load_workbook(path, data_only=True)

    # find whichever sheet contains "State Name" (may not be Sheet 1)
    ws = None
    data_start: int | None = None
    for sheet in wb.worksheets:
        for i, row in enumerate(sheet.iter_rows(min_row=1, max_row=5, values_only=True), 1):
            if any("state name" in str(c or "").lower() for c in row):
                ws = sheet
                data_start = i + 1
                break
        if ws is not None:
            break

    if ws is None or data_start is None:
        raise ValueError(
            "Cannot find 'State Name' header in any sheet of the campaign Excel."
        )

    rows: list[CampaignRow] = []
    for row in ws.iter_rows(min_row=data_start, values_only=True):
        padded = (row + (None,) * 9)[:9]
        state, issues, solution, cta, platform, posting_date, length_str, tone, priority = padded
        if not state:
            continue

        length_str = str(length_str or "60 sec").strip()
        try:
            length_sec = parse_length(length_str)
        except ValueError:
            length_sec = 60.0

        rows.append(CampaignRow(
            state=str(state).strip(),
            issues=str(issues or "").strip(),
            solution=str(solution or "").strip(),
            cta=str(cta or "").strip(),
            platform=str(platform or "").strip(),
            posting_date=str(posting_date or "").strip(),
            length_str=length_str,
            length_sec=length_sec,
            tone=str(tone or "").strip(),
            priority=float(priority or 0),
        ))

    if not rows:
        raise ValueError("Campaign Excel contains no data rows.")
    return rows


def _find_col(headers: list[str], *keywords: str) -> int | None:
    """Return the index of the first header cell whose text contains any keyword."""
    for kw in keywords:
        for i, h in enumerate(headers):
            if kw in h.lower():
                return i
    return None


def parse_excel(path: Path) -> ExcelData:
    """Parse the video-data Excel workbook.

    Auto-detects column layout from the header row. Supports:
      3-col: Slide | Title | Voiceover / Content / Script / Narration
      4-col: Slide | Title | Duration / Time | Content / Voiceover
    Sheet2 (optional): label | URL  (presentation download link)
    """
    try:
        import openpyxl
    except ImportError:
        raise ImportError("openpyxl is required for Excel input: pip install openpyxl")

    import re

    wb  = openpyxl.load_workbook(path, data_only=True)
    ws1 = wb.worksheets[0]

    all_rows = list(ws1.iter_rows(min_row=1, values_only=True))
    if not all_rows:
        return ExcelData(slides=[], presentation_url=None, total_planned_duration_s=0.0, has_timing=False)

    headers = [str(c or "").strip() for c in all_rows[0]]
    hdrs_lc = [h.lower() for h in headers]

    slide_col   = _find_col(hdrs_lc, "slide") or 0
    dur_col     = _find_col(hdrs_lc, "duration", "time range", "timing", "start")
    content_col = _find_col(hdrs_lc, "voiceover", "content", "script", "narration", "text")
    if content_col is None:
        content_col = len(headers) - 1  # last column as fallback

    slides: list[SlideRow] = []
    for idx, row in enumerate(all_rows[1:], start=1):
        padded = row + (None,) * 6
        slide_no = padded[slide_col]
        if slide_no is None:
            break
        content  = str(padded[content_col] or "").strip()
        dur_str  = str(padded[dur_col] or "") if dur_col is not None else ""
        start_s, end_s = _parse_range(dur_str)
        planned_dur    = max(end_s - start_s, 0.1)
        slides.append(SlideRow(
            slide=idx,
            title=str(padded[1] or "").strip(),
            start_s=start_s,
            end_s=end_s,
            planned_duration_s=planned_dur,
            content=content,
        ))

    presentation_url: str | None = None
    if len(wb.worksheets) > 1:
        for row in wb.worksheets[1].iter_rows(min_row=1, values_only=True):
            for cell in row:
                val = str(cell or "").strip()
                if val.startswith("http"):
                    presentation_url = val
                    break
            if presentation_url:
                break

    total = slides[-1]["end_s"] if slides else 0.0
    return ExcelData(
        slides=slides,
        presentation_url=presentation_url,
        total_planned_duration_s=total,
        has_timing=dur_col is not None,
    )


def build_script_from_excel(slides: list[SlideRow]) -> str:
    """Build a narration script with [slide: N] markers from slide data.

    Collapses multi-line paragraph breaks within each slide's content to single
    newlines — matching the reference script format for clean audio/video sync.
    """
    import re
    parts: list[str] = []
    for sl in slides:
        parts.append(f"[slide: {sl['slide']}]")
        if sl["content"]:
            normalised = re.sub(r"\n{2,}", "\n", sl["content"])
            parts.append(normalised)
        parts.append("")
    return "\n".join(parts).strip()


def download_presentation(url: str, out_path: Path) -> Path:
    """Download a presentation PDF from a URL.

    Handles Google Drive sharing links (converts to direct download).
    """
    file_id = _gdrive_file_id(url)
    if file_id:
        download_url = (
            f"https://drive.usercontent.google.com/download"
            f"?id={file_id}&export=download&authuser=0&confirm=t"
        )
    else:
        download_url = url

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(
        follow_redirects=True,
        timeout=httpx.Timeout(30.0, read=300.0),
    ) as client:
        with client.stream("GET", download_url) as resp:
            resp.raise_for_status()
            with open(out_path, "wb") as fh:
                for chunk in resp.iter_bytes(8192):
                    fh.write(chunk)

    if out_path.stat().st_size == 0:
        raise RuntimeError(f"Downloaded presentation is empty: {out_path}")
    return out_path
