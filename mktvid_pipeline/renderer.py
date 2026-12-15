"""Call Remotion CLI to render a MarketingVideo from a config dict."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

# Location of the Remotion project relative to this file's package root
_REMOTION_DIR = Path(__file__).parent.parent / "remotion"


def render_video(
    config: dict,
    audio_dir: Path,
    out_path: Path,
    remotion_dir: Path = _REMOTION_DIR,
    concurrency: int = 4,
) -> Path:
    """Render a Remotion MarketingVideo and write the result to out_path.

    Steps:
    1. Copy scene audio files into remotion/public/audio/
    2. Write the config as a props JSON file
    3. Run `npx remotion render` with those props
    4. Return the rendered video path
    """
    # ── 1. stage audio files ───────────────────────────────────────────────────
    public_audio = remotion_dir / "public" / "audio"
    public_audio.mkdir(parents=True, exist_ok=True)

    for scene in config.get("scenes", []):
        audio_file = scene.get("audioFile")
        if audio_file:
            src = audio_dir / audio_file
            dst = public_audio / audio_file
            if src.exists() and not dst.exists():
                shutil.copy2(src, dst)

    # ── 2. write props ─────────────────────────────────────────────────────────
    props_path = remotion_dir / "_render_props.json"
    props_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")

    # ── 3. run Remotion render ─────────────────────────────────────────────────
    # Use absolute paths — Remotion runs from remotion_dir so relative paths
    # would be resolved relative to that directory, not the caller's cwd.
    abs_out = out_path.resolve()
    abs_out.parent.mkdir(parents=True, exist_ok=True)
    abs_props = props_path.resolve()

    cmd = [
        "npx", "remotion", "render",
        "src/index.ts",
        "MarketingVideo",
        str(abs_out),
        "--props", str(abs_props),
        "--concurrency", str(concurrency),
        "--log", "verbose",
    ]

    result = subprocess.run(
        cmd,
        cwd=str(remotion_dir),
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"Remotion render failed (exit {result.returncode}):\n"
            f"{result.stderr[-3000:]}"
        )

    if not abs_out.exists():
        raise RuntimeError(
            f"Remotion finished but output not found: {abs_out}\n"
            f"stdout: {result.stdout[-1000:]}\nstderr: {result.stderr[-1000:]}"
        )

    # Clean up temp props file
    abs_props.unlink(missing_ok=True)

    return abs_out
