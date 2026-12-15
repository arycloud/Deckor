from __future__ import annotations

import re

_BLANK_LINE = re.compile(r"\n{2,}")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def segment_script(text: str, target_words_per_slide: int = 15) -> list[str]:
    """Split narration text into per-slide segments.

    Strategy:
      1. Try blank-line paragraph splits first (well-structured scripts).
      2. Fall back to sentence-boundary grouping targeting ~target_words_per_slide.
         (Handles PDF-extracted text where lines are wrapped with single \\n.)
    """
    # Try paragraph-based split
    paragraphs = [p.strip() for p in _BLANK_LINE.split(text)]
    paragraphs = [p for p in paragraphs if len(p.split()) >= 4]

    if len(paragraphs) >= 2:
        return _enforce_limits(paragraphs)

    # PDF line-wrapping: single \n is word-wrap, not a section boundary
    flat = re.sub(r"\n", " ", text)
    flat = re.sub(r"  +", " ", flat).strip()

    sentences = [s.strip() for s in _SENTENCE_END.split(flat) if s.strip()]
    if len(sentences) <= 1:
        return [flat]

    return _group_by_target(sentences, target_words_per_slide)


def _group_by_target(sentences: list[str], target: int) -> list[str]:
    """Greedily group sentences into slides until target word count is hit."""
    groups: list[list[str]] = []
    current: list[str] = []
    current_words = 0

    for sentence in sentences:
        words = len(sentence.split())
        if current_words >= target and current:
            groups.append(current)
            current = [sentence]
            current_words = words
        else:
            current.append(sentence)
            current_words += words

    if current:
        groups.append(current)

    return _enforce_limits([" ".join(g) for g in groups])


def _enforce_limits(segments: list[str], max_slides: int = 12, min_words: int = 8) -> list[str]:
    """Merge shortest adjacent pairs when over the slide cap.
    Also absorb trailing stubs shorter than min_words into the previous slide.
    """
    # Absorb short trailing/leading stubs
    while len(segments) > 1 and len(segments[-1].split()) < min_words:
        segments[-2] = segments[-2] + " " + segments[-1]
        del segments[-1]
    while len(segments) > 1 and len(segments[0].split()) < min_words:
        segments[1] = segments[0] + " " + segments[1]
        del segments[0]

    # Cap at max_slides
    while len(segments) > max_slides:
        idx = min(range(len(segments) - 1), key=lambda i: len(segments[i].split()))
        segments[idx] = segments[idx] + " " + segments[idx + 1]
        del segments[idx + 1]

    return segments


def inject_markers(segments: list[str]) -> str:
    """Combine segments into a [slide: N]-annotated script string.

    Appends '...' at the end of each non-final segment so ElevenLabs produces
    a natural ~400ms breath-pause at every slide transition.
    """
    parts = []
    for i, seg in enumerate(segments, 1):
        text = seg.rstrip()
        if i < len(segments):
            # '.' → '...'  |  '...' → kept  |  no punct → add '.'
            if text.endswith("..."):
                pass
            elif text.endswith("."):
                text += ".."
            elif text.endswith(("!", "?")):
                pass  # already a hard stop — ElevenLabs will pause naturally
            else:
                text += "."
        parts.append(f"[slide: {i}]\n{text}")
    return "\n\n".join(parts)
