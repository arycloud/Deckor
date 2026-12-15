from __future__ import annotations

import json
from pathlib import Path

from video_pipeline.script import split_by_markers


def build_equal_timing(
    audio_duration: float,
    slide_count: int,
    intro_seconds: float = 0.0,
    outro_seconds: float = 0.0,
) -> list[dict]:
    narration_duration = audio_duration - intro_seconds - outro_seconds
    if narration_duration <= 0:
        narration_duration = audio_duration
    per_slide = narration_duration / slide_count

    timing: list[dict] = []
    elapsed = 0.0
    for i in range(slide_count):
        start = intro_seconds + elapsed
        if i == slide_count - 1:
            # Last slide absorbs any rounding remainder so total == audio_duration exactly
            duration = round(narration_duration - elapsed, 3)
        else:
            duration = round(per_slide, 3)
        timing.append({"slide": i + 1, "start": round(start, 3), "duration": duration})
        elapsed += duration
    return timing


def build_marker_timing(
    script_path: Path,
    audio_duration: float,
    slide_count: int,
    intro_seconds: float = 0.0,
    outro_seconds: float = 0.0,
) -> list[dict]:
    sections = split_by_markers(script_path)
    if not sections:
        return build_equal_timing(audio_duration, slide_count, intro_seconds, outro_seconds)

    # Validate markers don't exceed slide count
    max_slide = max(s["slide"] for s in sections)
    if max_slide > slide_count:
        raise ValueError(
            f"Script marker references slide {max_slide} but PDF only has {slide_count} slides"
        )

    total_words = sum(len(s["text"].split()) for s in sections)
    narration_duration = audio_duration - intro_seconds - outro_seconds

    timing: list[dict] = []
    elapsed = 0.0
    for idx, s in enumerate(sections):
        words = len(s["text"].split())
        proportion = words / total_words if total_words > 0 else 1 / len(sections)
        if idx == len(sections) - 1:
            duration = round(narration_duration - elapsed, 3)
        else:
            duration = round(narration_duration * proportion, 3)
        timing.append(
            {
                "slide": s["slide"],
                "start": round(intro_seconds + elapsed, 3),
                "duration": duration,
            }
        )
        elapsed += duration

    return timing


def build_alignment_timing(
    alignment: dict,
    segments: list[dict],
    audio_duration: float,
    start_offset: float = 0.0,
) -> list[dict]:
    """Build per-slide timing from ElevenLabs character-level alignment data.

    Each segment's start time is the timestamp of its first character in the
    alignment array; duration runs until the next segment's start (or audio end).

    start_offset is added to every timestamp — use it when silence has been
    prepended to the audio track (e.g. cover_duration × leading_silent_count).
    """
    char_starts = alignment.get("character_start_times_seconds", [])
    total_chars = len(char_starts)

    if not char_starts or not segments:
        return []

    def _ts(char_offset: int) -> float:
        idx = max(0, min(char_offset, total_chars - 1))
        return char_starts[idx] + start_offset

    timing: list[dict] = []
    for i, seg in enumerate(segments):
        start_time = _ts(seg["start_char"])
        end_time = _ts(segments[i + 1]["start_char"]) if i + 1 < len(segments) else audio_duration
        duration = round(end_time - start_time, 3)
        timing.append({
            "slide": seg["slide"],
            "start": round(start_time, 3),
            "duration": max(duration, 0.1),
        })

    return timing


def build_excel_timing(
    excel_slides: list[dict],
    audio_duration: float,
) -> list[dict]:
    """Build timing using planned durations from Excel, proportionally scaled to actual audio.

    Each slide's share = (planned_duration / total_planned) * audio_duration.
    The last slide absorbs any rounding remainder so total == audio_duration exactly.
    """
    total_planned = sum(s["planned_duration_s"] for s in excel_slides)
    if total_planned <= 0:
        total_planned = len(excel_slides)

    timing: list[dict] = []
    elapsed = 0.0
    n = len(excel_slides)
    for i, sl in enumerate(excel_slides):
        weight = sl["planned_duration_s"] / total_planned
        if i == n - 1:
            duration = round(audio_duration - elapsed, 3)
        else:
            duration = round(audio_duration * weight, 3)
        timing.append({
            "slide":    sl["slide"],
            "start":    round(elapsed, 3),
            "duration": max(duration, 0.1),
        })
        elapsed += duration
    return timing


def write_ffmpeg_concat(
    timing: list[dict], slides_dir: Path, concat_path: Path
) -> None:
    lines: list[str] = []
    for entry in timing:
        slide_file = slides_dir / f"slide-{entry['slide']:03d}.png"
        lines.append(f"file '{slide_file}'")
        lines.append(f"duration {entry['duration']:.3f}")

    # FFmpeg concat requires the last file to be listed without duration
    if timing:
        last = slides_dir / f"slide-{timing[-1]['slide']:03d}.png"
        lines.append(f"file '{last}'")

    concat_path.write_text("\n".join(lines) + "\n")


def build_timing_with_cover_silence(
    tts_segments: list[dict],
    slide_count: int,
    audio_duration: float,
    leading_silent_count: int,
    cover_duration: float = 2.5,
) -> list[dict]:
    """Build timing where leading slides (no voiceover) occupy fixed silent time.

    Requires that the audio track already has leading_silent_count * cover_duration
    seconds of silence prepended before the narration.
    The narration portion is split equally across the voiced slides.
    """
    silent_total   = leading_silent_count * cover_duration
    voiced_dur     = max(audio_duration - silent_total, 0.1)
    voiced_count   = slide_count - leading_silent_count
    per_voiced     = voiced_dur / voiced_count if voiced_count > 0 else 0.1

    timing: list[dict] = []
    elapsed = 0.0
    voiced_elapsed = 0.0
    voiced_idx = 0
    for slide_num in range(1, slide_count + 1):
        if slide_num <= leading_silent_count:
            duration = cover_duration
        else:
            voiced_idx += 1
            if voiced_idx == voiced_count:
                duration = round(voiced_dur - voiced_elapsed, 3)
            else:
                duration = round(per_voiced, 3)
            voiced_elapsed += duration
        timing.append({
            "slide":    slide_num,
            "start":    round(elapsed, 3),
            "duration": max(duration, 0.1),
        })
        elapsed += duration
    return timing


def save_timing(timing: list[dict], timing_dir: Path) -> None:
    (timing_dir / "slide_timing.json").write_text(json.dumps(timing, indent=2))
