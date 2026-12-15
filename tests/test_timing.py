import pytest
from video_pipeline.timing import build_equal_timing


def test_equal_timing_total_duration():
    timing = build_equal_timing(audio_duration=60.0, slide_count=4)
    total = sum(t["duration"] for t in timing)
    assert abs(total - 60.0) < 0.01


def test_equal_timing_slide_count():
    timing = build_equal_timing(audio_duration=120.0, slide_count=6)
    assert len(timing) == 6


def test_equal_timing_with_intro():
    timing = build_equal_timing(audio_duration=120.0, slide_count=4, intro_seconds=5.0)
    assert timing[0]["start"] == pytest.approx(5.0, abs=0.01)
    total = sum(t["duration"] for t in timing)
    assert abs(total - 115.0) < 0.01
