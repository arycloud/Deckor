from __future__ import annotations

import json
import re
from pathlib import Path


_SLIDE_MARKER = re.compile(r"\[slide:\s*(\d+)\]", re.IGNORECASE)
_HEADING = re.compile(r"^#{1,6}\s+.*$", re.MULTILINE)
_INTERNAL_NOTE = re.compile(r"\[(?!slide:)[^\]]+\]", re.IGNORECASE)
_MULTI_BLANK = re.compile(r"\n{3,}")


def _clean_section(text: str) -> str:
    text = _HEADING.sub("", text)
    text = _INTERNAL_NOTE.sub("", text)
    text = _MULTI_BLANK.sub("\n\n", text)
    return text.strip()


def normalize_script(source: Path, out_dir: Path) -> dict:
    raw = source.read_text(encoding="utf-8")

    # Extract slide markers before stripping them
    markers: list[dict] = []
    for m in _SLIDE_MARKER.finditer(raw):
        markers.append({"slide": int(m.group(1)), "char_offset": m.start()})

    text = raw
    text = _HEADING.sub("", text)
    text = _SLIDE_MARKER.sub("", text)
    text = _INTERNAL_NOTE.sub("", text)
    text = _MULTI_BLANK.sub("\n\n", text)
    text = text.strip()

    out_txt = out_dir / "script.normalized.txt"
    out_txt.write_text(text, encoding="utf-8")

    words = len(text.split())
    chars = len(text)
    estimated_duration = words / 2.5  # ~150 wpm at 2.5 words/sec

    stats = {
        "char_count": chars,
        "word_count": words,
        "estimated_duration_seconds": round(estimated_duration, 1),
        "marker_count": len(markers),
        "markers": markers,
    }
    (out_dir / "script_stats.json").write_text(json.dumps(stats, indent=2))

    return stats


def prepare_tts_segments(source: Path) -> dict:
    """Parse script into clean TTS text + per-slide character offsets.

    Returns:
        {
          "text": str,       — clean text to send to TTS (markers/headings stripped)
          "segments": [      — character ranges in 'text' per slide
            {"slide": int, "start_char": int, "end_char": int}, ...
          ]
        }

    When no markers are found, returns a single segment covering the whole text.
    """
    raw = source.read_text(encoding="utf-8")
    parts = _SLIDE_MARKER.split(raw)

    if len(parts) < 3:
        clean = _clean_section(raw)
        return {
            "text": clean,
            "segments": [{"slide": 1, "start_char": 0, "end_char": len(clean)}],
        }

    text_parts: list[str] = []
    segments: list[dict] = []
    pos = 0

    i = 1
    while i < len(parts) - 1:
        slide_num = int(parts[i])
        section = _clean_section(parts[i + 1])
        if section:
            start = pos
            text_parts.append(section)
            pos += len(section)
            has_next = (i + 2 < len(parts) - 1)
            if has_next:
                text_parts.append("\n\n")
                pos += 2
            segments.append({"slide": slide_num, "start_char": start, "end_char": pos})
        i += 2

    return {"text": "".join(text_parts), "segments": segments}


def split_by_markers(source: Path) -> list[dict]:
    """Return list of {slide, text} sections split by [slide: N] markers."""
    raw = source.read_text(encoding="utf-8")
    parts = _SLIDE_MARKER.split(raw)
    # parts alternates: [pre_text, slide_num, text, slide_num, text, ...]
    sections: list[dict] = []
    if len(parts) < 3:
        return []
    i = 1
    while i < len(parts) - 1:
        slide_num = int(parts[i])
        text = parts[i + 1].strip()
        sections.append({"slide": slide_num, "text": text})
        i += 2
    return sections
