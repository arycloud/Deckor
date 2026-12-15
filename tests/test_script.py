import pytest
from pathlib import Path
import tempfile

from video_pipeline.script import normalize_script, split_by_markers


SAMPLE_SCRIPT = """\
# Section One

[slide: 1]
This is the opening narration for the first slide.
It has multiple sentences and enough content to be meaningful.

# Section Two

[slide: 2]
Here is the second section of narration.
This covers the next topic in detail.
"""


def test_normalize_removes_headings():
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "script.md"
        src.write_text(SAMPLE_SCRIPT)
        stats = normalize_script(src, Path(tmp))
        normalized = (Path(tmp) / "script.normalized.txt").read_text()
        assert "# Section" not in normalized
        assert "opening narration" in normalized


def test_normalize_stats():
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "script.md"
        src.write_text(SAMPLE_SCRIPT)
        stats = normalize_script(src, Path(tmp))
        assert stats["word_count"] > 0
        assert stats["marker_count"] == 2
        assert stats["estimated_duration_seconds"] > 0


def test_split_by_markers():
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "script.md"
        src.write_text(SAMPLE_SCRIPT)
        sections = split_by_markers(src)
        assert len(sections) == 2
        assert sections[0]["slide"] == 1
        assert sections[1]["slide"] == 2
        assert "opening narration" in sections[0]["text"]
