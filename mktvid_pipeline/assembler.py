"""Assemble final MP4: optional intro + main video + optional outro via ffmpeg."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

_DEFAULT_FFMPEG = os.environ.get("FFMPEG_BIN", "ffmpeg")


def assemble_final(
    main_video: Path,
    out_path: Path,
    intro: Path | None = None,
    outro: Path | None = None,
    ffmpeg_bin: str = _DEFAULT_FFMPEG,
    crf: int = 18,
    audio_bitrate: str = "192k",
) -> Path:
    """Concatenate intro + main + outro into a single MP4.

    If neither intro nor outro is given, just moves the main video to out_path.
    Re-encodes to ensure clean stream compatibility.
    """
    clips = [p for p in [intro, main_video, outro] if p is not None]

    if len(clips) == 1:
        # No concat needed — just copy/rename
        if clips[0] != out_path:
            import shutil
            shutil.copy2(clips[0], out_path)
        return out_path

    # Write a temp concat list
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    ) as f:
        for clip in clips:
            f.write(f"file '{clip.resolve()}'\n")
        concat_file = Path(f.name)

    try:
        cmd = [
            ffmpeg_bin, "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", str(crf),
            "-c:a", "aac",
            "-b:a", audio_bitrate,
            "-movflags", "+faststart",
            str(out_path),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(
                f"ffmpeg assembly failed:\n{result.stderr[-1500:]}"
            )
    finally:
        concat_file.unlink(missing_ok=True)

    return out_path
