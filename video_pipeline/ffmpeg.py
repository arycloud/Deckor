from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path


def _run(cmd: list[str | Path], check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(
        [str(c) for c in cmd],
        capture_output=True,
        text=True,
    )
    if check and result.returncode != 0:
        raise RuntimeError(
            f"Command failed (exit {result.returncode}):\n"
            f"  {' '.join(str(c) for c in cmd)}\n"
            f"stderr: {result.stderr[-2000:]}"
        )
    return result


def probe_audio(ffmpeg_bin: Path, audio_path: Path) -> dict:
    ffprobe = ffmpeg_bin.parent / "ffprobe"
    result = _run(
        [
            ffprobe,
            "-v", "quiet",
            "-print_format", "json",
            "-show_streams",
            "-show_format",
            str(audio_path),
        ]
    )
    data = json.loads(result.stdout)
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})

    duration = float(fmt.get("duration") or audio_stream.get("duration", 0))
    if duration <= 0:
        raise ValueError(f"Audio file has zero duration: {audio_path}")

    return {
        "duration": duration,
        "codec": audio_stream.get("codec_name", "unknown"),
        "sample_rate": audio_stream.get("sample_rate", "unknown"),
        "channels": audio_stream.get("channels", 0),
        "bit_rate": fmt.get("bit_rate", "unknown"),
        "size_bytes": int(fmt.get("size", 0)),
    }


def render_silent_video(
    ffmpeg_bin: Path,
    concat_file: Path,
    out_path: Path,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    bg_color: str = "black",
    crf: int = 20,
    duration: float | None = None,
) -> None:
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={bg_color}"
    )
    cmd = [
        ffmpeg_bin,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-vf", vf,
        "-r", str(fps),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-crf", str(crf),
        "-preset", "veryfast",
    ]
    # Use -frames:v instead of -t to control output length.
    # -t on image-concat input has a PTS-quantization bug: when -t equals the
    # sum of explicit concat durations, FFmpeg cuts several seconds early.
    # -frames:v ceil(duration * fps) produces exactly one frame more than the
    # audio length, giving -shortest in mux_audio a clean single-frame cut.
    if duration is not None:
        n_frames = math.ceil(duration * fps)
        cmd.extend(["-frames:v", str(n_frames)])
    cmd.append(str(out_path))
    _run(cmd)


def mux_audio(
    ffmpeg_bin: Path,
    video_path: Path,
    audio_path: Path,
    out_path: Path,
) -> None:
    _run(
        [
            ffmpeg_bin,
            "-y",
            "-i", str(video_path),
            "-i", str(audio_path),
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-shortest",          # trim to the shorter stream (audio)
            "-movflags", "+faststart",
            str(out_path),
        ]
    )


def prepend_silence(
    ffmpeg_bin: Path,
    audio_path: Path,
    silence_seconds: float,
    out_path: Path,
) -> None:
    """Prepend `silence_seconds` of silence before audio_path → out_path."""
    import tempfile, os
    silence_path = out_path.parent / "_cover_silence.mp3"
    concat_list  = out_path.parent / "_silence_concat.txt"
    try:
        _run([
            ffmpeg_bin, "-y",
            "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo",
            "-t", str(silence_seconds),
            "-c:a", "libmp3lame", "-q:a", "4",
            str(silence_path),
        ])
        concat_list.write_text(
            f"file '{silence_path.resolve()}'\nfile '{audio_path.resolve()}'\n"
        )
        _run([
            ffmpeg_bin, "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_list),
            "-c", "copy",
            str(out_path),
        ])
    finally:
        silence_path.unlink(missing_ok=True)
        concat_list.unlink(missing_ok=True)


def probe_video(ffmpeg_bin: Path, video_path: Path) -> dict:
    ffprobe = ffmpeg_bin.parent / "ffprobe"
    result = _run(
        [
            ffprobe,
            "-v", "quiet",
            "-print_format", "json",
            "-show_streams",
            "-show_format",
            str(video_path),
        ]
    )
    data = json.loads(result.stdout)
    fmt = data.get("format", {})
    streams = data.get("streams", [])

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    duration = float(fmt.get("duration", 0))
    size = int(fmt.get("size", 0))

    return {
        "duration": duration,
        "size_bytes": size,
        "has_video": video_stream is not None,
        "has_audio": audio_stream is not None,
        "width": int(video_stream.get("width", 0)) if video_stream else 0,
        "height": int(video_stream.get("height", 0)) if video_stream else 0,
        "video_codec": video_stream.get("codec_name") if video_stream else None,
        "audio_codec": audio_stream.get("codec_name") if audio_stream else None,
    }


def extract_thumbnails(
    ffmpeg_bin: Path,
    video_path: Path,
    out_dir: Path,
    video_duration: float,
    count: int = 5,
) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    percentages = [0.0, 0.25, 0.50, 0.75, 0.95]
    paths: list[Path] = []
    for pct in percentages[:count]:
        t = video_duration * pct
        out_file = out_dir / f"thumb_{int(pct * 100):03d}pct.jpg"
        _run(
            [
                ffmpeg_bin,
                "-y",
                "-ss", f"{t:.2f}",
                "-i", str(video_path),
                "-frames:v", "1",
                "-q:v", "3",
                str(out_file),
            ]
        )
        paths.append(out_file)
    return paths
