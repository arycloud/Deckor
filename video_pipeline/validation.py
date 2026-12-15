from __future__ import annotations

from pathlib import Path

from video_pipeline.ffmpeg import probe_video


def validate_video(
    ffmpeg_bin: Path,
    video_path: Path,
    audio_duration: float,
    expected_width: int = 1920,
    expected_height: int = 1080,
    duration_tolerance: float = 1.0,
) -> dict:
    probe = probe_video(ffmpeg_bin, video_path)
    issues: list[str] = []

    if not probe["has_video"]:
        issues.append("No video stream found")
    if not probe["has_audio"]:
        issues.append("No audio stream found")
    if probe["size_bytes"] == 0:
        issues.append("Output file is zero bytes")
    if probe["width"] != expected_width or probe["height"] != expected_height:
        issues.append(
            f"Resolution mismatch: got {probe['width']}x{probe['height']}, "
            f"expected {expected_width}x{expected_height}"
        )

    duration_diff = abs(probe["duration"] - audio_duration)
    if duration_diff > duration_tolerance:
        issues.append(
            f"Duration mismatch: video={probe['duration']:.2f}s, "
            f"audio={audio_duration:.2f}s (diff={duration_diff:.2f}s)"
        )

    return {
        "passed": len(issues) == 0,
        "issues": issues,
        "probe": probe,
    }
