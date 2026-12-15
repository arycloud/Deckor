from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

from prefect import flow, task

from video_pipeline.config import RunConfig
from video_pipeline.workspace import Workspace, make_workspace, resolve_output_dir, write_manifest
from video_pipeline.script import normalize_script
from video_pipeline.pdf_render import render_pdf_slides
from video_pipeline.timing import build_equal_timing, build_marker_timing, write_ffmpeg_concat, save_timing
from video_pipeline.ffmpeg import probe_audio, render_silent_video, mux_audio, extract_thumbnails
from video_pipeline.validation import validate_video
from video_pipeline.reporting import write_validation_report
from video_pipeline.events import emit


def _project_root() -> Path:
    return Path(__file__).parent.parent


# ── tasks ─────────────────────────────────────────────────────────────────────

@task(name="validate_inputs")
def task_validate_inputs(cfg: RunConfig) -> None:
    emit("progress", "validate_inputs", "Validating inputs…", 2)

    if not cfg.script.exists():
        raise FileNotFoundError(f"Script not found: {cfg.script}")
    if len(cfg.script.read_text()) < 50:
        raise ValueError("Script file appears to be too short")

    if not cfg.presentation.exists():
        raise FileNotFoundError(f"PDF not found: {cfg.presentation}")

    if not cfg.ffmpeg_bin.exists() or not cfg.ffmpeg_bin.is_file():
        raise FileNotFoundError(f"FFmpeg not found: {cfg.ffmpeg_bin}")

    if cfg.audio is not None:
        if not cfg.audio.exists():
            raise FileNotFoundError(f"Audio file not found: {cfg.audio}")
    else:
        if not cfg.elevenlabs_api_key:
            raise ValueError("ELEVENLABS_API_KEY is required when --audio is not provided")
        if not cfg.voice_id:
            raise ValueError("--voice-id is required when --audio is not provided")

    emit("progress", "validate_inputs", "Inputs validated", 5)


@task(name="prepare_workspace")
def task_prepare_workspace(cfg: RunConfig) -> tuple[Workspace, Path]:
    emit("progress", "prepare_workspace", "Creating temporary workspace…", 8)
    ws = make_workspace(_project_root())
    ws.create()
    out_dir = resolve_output_dir(cfg.out, _project_root())
    out_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(cfg.script, ws.input / ("source-script" + cfg.script.suffix))
    shutil.copy2(cfg.presentation, ws.input / "source.pdf")

    manifest = {
        "run_id": ws.run_id,
        "started_at": datetime.now().isoformat(),
        "inputs": {
            "script": str(cfg.script),
            "presentation": str(cfg.presentation),
            "audio": str(cfg.audio) if cfg.audio else None,
            "voice_id": cfg.voice_id,
        },
        "options": {
            "timing_mode": cfg.timing_mode,
            "resolution": cfg.resolution,
            "fps": cfg.fps,
        },
        "workspace": str(ws.root),
        "output_dir": str(out_dir),
    }
    write_manifest(ws.root / "manifest.json", manifest)
    emit("progress", "prepare_workspace", f"Workspace: {ws.root}", 10)
    return ws, out_dir


@task(name="normalize_script")
def task_normalize_script(cfg: RunConfig, ws: Workspace) -> dict:
    emit("progress", "normalize_script", "Normalizing script…", 15)
    stats = normalize_script(cfg.script, ws.input)
    emit(
        "log",
        "normalize_script",
        f"Script: {stats['word_count']} words, ~{stats['estimated_duration_seconds']}s estimated",
    )
    return stats


@task(name="audio", retries=3, retry_delay_seconds=5)
def task_audio(cfg: RunConfig, ws: Workspace) -> Path:
    narration_path = ws.audio_dir / "narration.mp3"

    if cfg.audio is not None:
        emit("progress", "audio", f"Reusing audio: {cfg.audio.name}", 20)
        shutil.copy2(cfg.audio, narration_path)
    else:
        emit("progress", "audio", "Requesting audio from ElevenLabs…", 20)
        from video_pipeline.elevenlabs_client import generate_audio

        script_text = (ws.input / ("source-script" + cfg.script.suffix)).read_text(encoding="utf-8")
        meta = generate_audio(
            api_key=cfg.elevenlabs_api_key,
            voice_id=cfg.voice_id,
            text=script_text,
            out_path=narration_path,
            model=cfg.elevenlabs_model,
            output_format=cfg.elevenlabs_output_format,
            cache_dir=cfg.elevenlabs_cache_dir,
        )
        if meta.get("cached"):
            emit("log", "audio", f"Cache hit — skipped API call  [{meta['request_hash']}]")
        else:
            emit("log", "audio", f"ElevenLabs audio generated  ({meta.get('size_bytes', 0) // 1024} KB)")

    return narration_path


@task(name="probe_audio")
def task_probe_audio(ffmpeg_bin: Path, audio_path: Path, ws: Workspace) -> dict:
    emit("progress", "probe_audio", "Probing audio…", 28)
    info = probe_audio(ffmpeg_bin, audio_path)
    (ws.audio_dir / "narration_metadata.json").write_text(json.dumps(info, indent=2))
    emit("log", "probe_audio", f"Audio: {info['duration']:.2f}s, {info['codec']}, {info['sample_rate']}Hz")
    return info


@task(name="render_slides")
def task_render_slides(cfg: RunConfig, ws: Workspace) -> dict:
    emit("progress", "render_slides", "Rendering PDF slides…", 35)
    manifest = render_pdf_slides(ws.input / "source.pdf", ws.slides_dir)
    emit("log", "render_slides", f"Rendered {manifest['page_count']} slides at {manifest['dpi']} DPI")
    return manifest


@task(name="build_timing")
def task_build_timing(
    cfg: RunConfig,
    ws: Workspace,
    audio_info: dict,
    slides_manifest: dict,
) -> list[dict]:
    emit("progress", "build_timing", f"Building timing ({cfg.timing_mode})…", 50)
    slide_count = slides_manifest["page_count"]
    audio_duration = audio_info["duration"]

    if cfg.timing_mode == "markers":
        timing = build_marker_timing(
            cfg.script, audio_duration, slide_count, cfg.intro_seconds, cfg.outro_seconds
        )
    else:
        timing = build_equal_timing(audio_duration, slide_count, cfg.intro_seconds, cfg.outro_seconds)

    save_timing(timing, ws.timing_dir)
    concat_path = ws.timing_dir / "ffmpeg_concat.txt"
    write_ffmpeg_concat(timing, ws.slides_dir, concat_path)
    emit("log", "build_timing", f"{slide_count} slides, {audio_duration:.2f}s audio, ~{audio_duration/slide_count:.1f}s/slide")
    return timing


@task(name="render_video", retries=1)
def task_render_video(cfg: RunConfig, ws: Workspace) -> Path:
    emit("progress", "render_video", "Rendering silent slide video…", 60)
    concat_path = ws.timing_dir / "ffmpeg_concat.txt"
    silent_path = ws.video_dir / "silent_slides.mp4"
    render_silent_video(
        cfg.ffmpeg_bin,
        concat_path,
        silent_path,
        cfg.width,
        cfg.height,
        cfg.fps,
        cfg.background_color,
    )
    emit("log", "render_video", f"Silent video: {silent_path.name}")
    return silent_path


@task(name="mux_audio", retries=1)
def task_mux_audio(cfg: RunConfig, ws: Workspace, silent_path: Path, audio_path: Path) -> Path:
    emit("progress", "mux_audio", "Muxing audio into video…", 75)
    final_path = ws.video_dir / "final.mp4"
    mux_audio(cfg.ffmpeg_bin, silent_path, audio_path, final_path)
    emit("log", "mux_audio", "Audio muxed successfully")
    return final_path


@task(name="validate_video")
def task_validate_video(cfg: RunConfig, ws: Workspace, final_path: Path, audio_info: dict) -> dict:
    emit("progress", "validate_video", "Validating final video…", 85)
    result = validate_video(cfg.ffmpeg_bin, final_path, audio_info["duration"], cfg.width, cfg.height)

    thumb_dir = ws.reports_dir / "thumbnails"
    probe = result["probe"]
    try:
        extract_thumbnails(cfg.ffmpeg_bin, final_path, thumb_dir, probe["duration"])
    except Exception:
        pass

    if not result["passed"]:
        emit("warning", "validate_video", f"Validation issues: {result['issues']}")
    return result


@task(name="write_report")
def task_write_report(
    cfg: RunConfig,
    ws: Workspace,
    audio_path: Path,
    audio_info: dict,
    slides_manifest: dict,
    validation: dict,
    out_dir: Path,
) -> None:
    emit("progress", "write_report", "Writing validation report…", 90)
    report_path = ws.reports_dir / "validation.md"
    write_validation_report(
        out_path=report_path,
        script_path=cfg.script,
        pdf_path=cfg.presentation,
        voice_id=cfg.voice_id,
        audio_reused=cfg.audio is not None,
        slide_count=slides_manifest["page_count"],
        audio_duration=audio_info["duration"],
        video_probe=validation,
        output_path=out_dir,
        warnings=[],
    )


@task(name="publish_outputs")
def task_publish_outputs(ws: Workspace, out_dir: Path, audio_path: Path) -> dict:
    emit("progress", "publish_outputs", "Publishing final outputs…", 93)
    final_video = ws.video_dir / "final.mp4"
    report = ws.reports_dir / "validation.md"

    shutil.copy2(final_video, out_dir / "final.mp4")
    shutil.copy2(audio_path, out_dir / "narration.mp3")
    shutil.copy2(report, out_dir / "validation.md")

    manifest_src = ws.root / "manifest.json"
    manifest_data = json.loads(manifest_src.read_text())
    manifest_data["completed_at"] = datetime.now().isoformat()
    manifest_data["outputs"] = {
        "video": str(out_dir / "final.mp4"),
        "audio": str(out_dir / "narration.mp3"),
        "report": str(out_dir / "validation.md"),
        "manifest": str(out_dir / "manifest.json"),
    }
    write_manifest(out_dir / "manifest.json", manifest_data)

    emit("log", "publish_outputs", f"Output: {out_dir}")
    return manifest_data


@task(name="cleanup")
def task_cleanup(ws: Workspace, cfg: RunConfig, success: bool) -> None:
    if success and not cfg.keep_temp:
        removed = ws.destroy()
        if removed:
            emit("log", "cleanup", "Temporary workspace removed")
        else:
            emit("warning", "cleanup", f"Could not remove temp workspace: {ws.root}")
    elif not success:
        emit("log", "cleanup", f"Kept temp workspace for debugging: {ws.root}")


# ── flow ──────────────────────────────────────────────────────────────────────

@flow(name="generate_video_from_pdf_flow", log_prints=False)
def generate_video_flow(cfg: RunConfig) -> dict:
    emit("started", "pipeline", "Deckor pipeline starting…", 0)

    ws: Workspace | None = None
    out_dir: Path | None = None
    success = False

    try:
        task_validate_inputs(cfg)
        ws, out_dir = task_prepare_workspace(cfg)
        task_normalize_script(cfg, ws)
        audio_path = task_audio(cfg, ws)
        audio_info = task_probe_audio(cfg.ffmpeg_bin, audio_path, ws)
        slides_manifest = task_render_slides(cfg, ws)
        task_build_timing(cfg, ws, audio_info, slides_manifest)
        silent_path = task_render_video(cfg, ws)
        final_path = task_mux_audio(cfg, ws, silent_path, audio_path)
        validation = task_validate_video(cfg, ws, final_path, audio_info)
        task_write_report(cfg, ws, audio_path, audio_info, slides_manifest, validation, out_dir)
        manifest = task_publish_outputs(ws, out_dir, audio_path)
        success = True

        emit("completed", "pipeline", f"Done! Output: {out_dir}", 100, {"output_dir": str(out_dir)})
        return manifest

    except Exception as exc:
        emit("failed", "pipeline", str(exc), data={"error": str(exc)})
        raise

    finally:
        if ws:
            task_cleanup(ws, cfg, success)
