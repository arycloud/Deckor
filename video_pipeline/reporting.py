from __future__ import annotations

from pathlib import Path


def write_validation_report(
    out_path: Path,
    script_path: Path,
    pdf_path: Path,
    voice_id: str,
    audio_reused: bool,
    slide_count: int,
    audio_duration: float,
    video_probe: dict,
    output_path: Path,
    warnings: list[str],
) -> None:
    passed = video_probe.get("passed", False)
    status = "PASSED" if passed else "FAILED"
    issues = video_probe.get("issues", [])

    lines = [
        "# Deckor Run Validation Report",
        "",
        f"**Status:** {status}",
        "",
        "## Inputs",
        f"- Script: `{script_path}`",
        f"- Presentation: `{pdf_path}`",
        f"- Voice ID: `{voice_id or 'N/A'}`",
        f"- Audio source: {'reused existing file' if audio_reused else 'generated via ElevenLabs'}",
        "",
        "## Results",
        f"- Slide count: {slide_count}",
        f"- Audio duration: {audio_duration:.2f}s",
        f"- Video duration: {video_probe['probe']['duration']:.2f}s",
        f"- Resolution: {video_probe['probe']['width']}x{video_probe['probe']['height']}",
        f"- Output: `{output_path}`",
        "",
    ]

    if issues:
        lines += ["## Validation Issues", ""]
        for issue in issues:
            lines.append(f"- {issue}")
        lines.append("")

    if warnings:
        lines += ["## Warnings", ""]
        for w in warnings:
            lines.append(f"- {w}")
        lines.append("")

    out_path.write_text("\n".join(lines), encoding="utf-8")
