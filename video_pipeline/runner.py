"""Direct pipeline runner — no Prefect, no asyncio, no event-loop conflicts.

Called from the TUI worker thread. Each step emits events via the events
module callback, which posts them to Textual's event loop via call_from_thread.
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

from video_pipeline.config import RunConfig
from video_pipeline.events import emit
from video_pipeline.ffmpeg import (
    extract_thumbnails,
    mux_audio,
    prepend_silence,
    probe_audio,
    render_silent_video,
)
from video_pipeline.pdf_render import render_pdf_slides
from video_pipeline.pptx_convert import needs_conversion, convert_to_pdf
from video_pipeline.reporting import write_validation_report
from video_pipeline.script import normalize_script
from video_pipeline.timing import (
    build_alignment_timing,
    build_equal_timing,
    build_excel_timing,
    build_marker_timing,
    build_timing_with_cover_silence,
    save_timing,
    write_ffmpeg_concat,
)
from video_pipeline.validation import validate_video
from video_pipeline.workspace import (
    Workspace,
    make_workspace,
    resolve_output_dir,
    write_manifest,
)


def _project_root() -> Path:
    return Path(__file__).parent.parent


def run_pipeline(cfg: RunConfig) -> dict:
    """Execute the full video generation pipeline synchronously.

    Emits progress/log/completed/failed events via video_pipeline.events.emit().
    Raises on failure after emitting the 'failed' event.
    """
    emit("started", "pipeline", "Deckor pipeline starting…", 0)

    ws: Workspace | None = None
    out_dir: Path | None = None
    success = False

    try:
        # ── 1. validate inputs ────────────────────────────────────────────────
        emit("progress", "validate_inputs", "Validating inputs…", 2)

        if cfg.excel_path is None and cfg.script is None:
            raise ValueError("Either --excel or --script is required")

        if cfg.excel_path is not None and not cfg.excel_path.exists():
            raise FileNotFoundError(f"Excel file not found: {cfg.excel_path}")

        if cfg.script is not None:
            if not cfg.script.exists():
                raise FileNotFoundError(f"Script not found: {cfg.script}")
            if len(cfg.script.read_text()) < 10:
                raise ValueError("Script file is too short")

        if cfg.presentation is not None:
            if not cfg.presentation.exists():
                raise FileNotFoundError(f"Presentation not found: {cfg.presentation}")
            if cfg.presentation.suffix.lower() not in {".pdf", ".pptx", ".ppt"}:
                raise ValueError(
                    f"Unsupported presentation format: {cfg.presentation.suffix}  "
                    f"(supported: .pdf, .pptx, .ppt)"
                )

        if not cfg.ffmpeg_bin.exists():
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

        # ── 2. workspace ──────────────────────────────────────────────────────
        emit("progress", "prepare_workspace", "Creating workspace…", 7)
        ws = make_workspace(_project_root())
        ws.create()
        out_dir = resolve_output_dir(cfg.out, _project_root())
        out_dir.mkdir(parents=True, exist_ok=True)

        # Local mutable references (may be overridden by Excel step)
        script_path: Path | None = cfg.script
        ws_prs_path: Path | None = None
        excel_slides: list[dict] | None = None
        excel_has_timing: bool = False
        cta_overlay_text: str = ""

        if cfg.presentation is not None:
            ws_prs_path = ws.input / ("source" + cfg.presentation.suffix)
            shutil.copy2(cfg.presentation, ws_prs_path)

        if cfg.script is not None:
            shutil.copy2(cfg.script, ws.input / ("source-script" + cfg.script.suffix))

        manifest_data: dict = {
            "run_id":     ws.run_id,
            "started_at": datetime.now().isoformat(),
            "inputs": {
                "excel":        str(cfg.excel_path) if cfg.excel_path else None,
                "state":        cfg.state or None,
                "script":       str(cfg.script) if cfg.script else None,
                "presentation": str(cfg.presentation) if cfg.presentation else "(auto)",
                "audio":        str(cfg.audio) if cfg.audio else None,
                "voice_id":     cfg.voice_id,
                "lang":         cfg.lang,
                "speaker":      cfg.speaker,
            },
            "options": {
                "timing_mode": cfg.timing_mode,
                "resolution":  cfg.resolution,
                "fps":         cfg.fps,
            },
            "workspace":  str(ws.root),
            "output_dir": str(out_dir),
        }
        write_manifest(ws.root / "manifest.json", manifest_data)
        emit("progress", "prepare_workspace", "Workspace ready", 9)

        # ── 3. Excel input  ───────────────────────────────────────────────────
        if cfg.excel_path is not None:
            emit("progress", "parse_excel", "Detecting Excel format…", 11)
            from video_pipeline.excel_source import detect_excel_format
            excel_fmt = detect_excel_format(cfg.excel_path)

            if excel_fmt == "campaign":
                # ── campaign (50-states marketing) format ─────────────────────
                from video_pipeline.excel_source import parse_campaign_excel
                campaign_rows = parse_campaign_excel(cfg.excel_path)

                if not cfg.state:
                    state_list = ", ".join(r["state"] for r in campaign_rows[:6])
                    raise ValueError(
                        "Campaign Excel requires --state <name> to select a state. "
                        f"Available (first 6): {state_list}…  "
                        "Use /batch to process all states at once."
                    )

                state_lower   = cfg.state.strip().lower()
                campaign_row  = next(
                    (r for r in campaign_rows if r["state"].lower() == state_lower),
                    None,
                )
                if campaign_row is None:
                    available = ", ".join(r["state"] for r in campaign_rows[:8])
                    raise ValueError(
                        f"State '{cfg.state}' not found in Excel. "
                        f"Available (first 8): {available}…"
                    )

                emit("log", "parse_excel",
                     f"{campaign_row['state']}  ·  {campaign_row['length_str']}"
                     f"  ·  tone: {campaign_row['tone']}")

                # generate narration script from structured row data
                emit("progress", "gen_script",
                     f"Generating script for {campaign_row['state']}…", 13)
                if not cfg.openai_api_key:
                    raise ValueError(
                        "OPENAI_API_KEY is required for script generation — add it to .env"
                    )
                from video_pipeline.script_gen import generate_script
                script_path = generate_script(
                    state_name=campaign_row["state"],
                    issues=campaign_row["issues"],
                    solution=campaign_row["solution"],
                    cta=campaign_row["cta"],
                    tone=campaign_row["tone"],
                    target_sec=campaign_row["length_sec"],
                    platform=campaign_row["platform"],
                    lang=cfg.lang,
                    out_dir=ws.input,
                    openai_api_key=cfg.openai_api_key,
                )
                emit("log", "gen_script", f"Script generated: {script_path.name}")
                cta_overlay_text = campaign_row["cta"]
                # no per-slide timing in campaign format → falls back to alignment/markers/equal

            else:
                # ── slide-by-slide format (Dr. Asad Zaman style) ─────────────
                from video_pipeline.excel_source import (
                    parse_excel,
                    build_script_from_excel,
                    download_presentation,
                )
                excel_data       = parse_excel(cfg.excel_path)
                excel_slides     = excel_data["slides"]
                excel_has_timing = excel_data.get("has_timing", False)

                generated_script = build_script_from_excel(excel_slides)
                script_path = ws.input / "source-script.md"
                script_path.write_text(generated_script, encoding="utf-8")

                planned_s = excel_data["total_planned_duration_s"]
                emit("log", "parse_excel",
                     f"{len(excel_slides)} slides  ·  {planned_s/60:.1f} min planned")

                if ws_prs_path is None and excel_data["presentation_url"]:
                    emit("progress", "parse_excel",
                         "Downloading presentation from Excel URL…", 13)
                    ws_prs_path = download_presentation(
                        excel_data["presentation_url"],
                        ws.input / "source.pdf",
                    )
                    emit("log", "parse_excel",
                         f"Downloaded: {ws_prs_path.name}  "
                         f"({ws_prs_path.stat().st_size // 1024} KB)")

        # ── 4. normalise script ───────────────────────────────────────────────
        emit("progress", "normalize_script", "Normalizing script…", 15)
        stats = normalize_script(script_path, ws.input)
        emit("log", "normalize_script",
             f"Script: {stats['word_count']} words, ~{stats['estimated_duration_seconds']}s estimated")

        # ── 5. generate presentation (if not provided and no Excel URL) ───────
        if ws_prs_path is None:
            if not cfg.gamma_api_key:
                raise ValueError(
                    "No presentation provided and GAMMA_API_KEY is not set — "
                    "either provide --pdf, use --excel with a URL, or add GAMMA_API_KEY"
                )
            emit("progress", "gen_presentation",
                 "Generating presentation with Gamma AI…", 18)
            from video_pipeline.presentation_gen import generate_presentation
            ws_prs_path = generate_presentation(
                script_path=script_path,
                out_dir=ws.input,
                gamma_api_key=cfg.gamma_api_key,
                num_cards=cfg.gamma_num_cards,
                lang=cfg.lang,
                image_source=cfg.gamma_image_source,
                extra_instructions=cfg.gamma_extra_instructions,
                image_style=cfg.gamma_image_style,
            )
            emit("log", "gen_presentation", f"Generated: {ws_prs_path.name}")

        # ── 6. translate script (if lang != en and audio not pre-supplied) ────
        # tts_script overrides script for TTS only (Gamma already used script above)
        script_for_tts = cfg.tts_script if cfg.tts_script else script_path
        if cfg.lang != "en" and cfg.audio is None:
            emit("progress", "translate", f"Translating script → {cfg.lang.upper()}…", 23)
            from video_pipeline.translation import translate_script
            script_for_tts = translate_script(
                script_path=script_path,
                target_lang=cfg.lang,
                out_dir=ws.input,
                openai_api_key=cfg.openai_api_key,
            )
            emit("log", "translate", f"Translated: {script_for_tts.name}")

        # ── 7. prepare TTS segments ───────────────────────────────────────────
        from video_pipeline.script import prepare_tts_segments
        tts_data     = prepare_tts_segments(script_for_tts)
        tts_text     = tts_data["text"]
        tts_segments = tts_data["segments"]
        has_markers  = len(tts_segments) > 1

        # ── 8. audio ──────────────────────────────────────────────────────────
        narration_path = ws.audio_dir / "narration.mp3"
        alignment: dict | None = None

        if cfg.audio is not None:
            emit("progress", "audio", f"Reusing audio: {cfg.audio.name}", 30)
            shutil.copy2(cfg.audio, narration_path)
        else:
            emit("progress", "audio", "Requesting audio from ElevenLabs…", 30)
            from video_pipeline.elevenlabs_client import (
                generate_audio,
                generate_audio_with_timestamps,
            )
            voice_settings: dict = {
                "stability":        cfg.elevenlabs_stability,
                "similarity_boost": cfg.elevenlabs_similarity_boost,
                "style":            cfg.elevenlabs_style,
                "speed":            cfg.elevenlabs_speed,
                "use_speaker_boost": True,
            }
            emit("log", "audio",
                 f"voice settings — speed: {cfg.elevenlabs_speed}  "
                 f"stability: {cfg.elevenlabs_stability}  "
                 f"style: {cfg.elevenlabs_style}")
            gen_fn = generate_audio_with_timestamps if has_markers else generate_audio
            meta: dict = {}
            for attempt in range(1, 4):
                try:
                    meta = gen_fn(
                        api_key=cfg.elevenlabs_api_key,
                        voice_id=cfg.voice_id,
                        text=tts_text,
                        out_path=narration_path,
                        model=cfg.elevenlabs_model,
                        output_format=cfg.elevenlabs_output_format,
                        cache_dir=cfg.elevenlabs_cache_dir,
                        voice_settings=voice_settings,
                        ffmpeg_bin=cfg.ffmpeg_bin,
                        language_code=cfg.lang,
                    )
                    break
                except Exception as exc:
                    if attempt == 3:
                        raise
                    emit("warning", "audio", f"TTS attempt {attempt} failed: {exc} — retrying…")
            alignment = meta.get("alignment") or None
            n_chunks  = meta.get("chunk_count", 1)
            chunk_label = f"  {n_chunks} chunks" if n_chunks > 1 else ""
            if meta.get("cached"):
                emit("log", "audio", f"Cache hit — skipped API call  [{meta['request_hash']}]")
            else:
                emit("log", "audio",
                     f"ElevenLabs audio generated  ({meta.get('size_bytes', 0) // 1024} KB{chunk_label})")

        # ── 9. probe audio ────────────────────────────────────────────────────
        emit("progress", "probe_audio", "Probing audio…", 42)
        audio_info = probe_audio(cfg.ffmpeg_bin, narration_path)
        (ws.audio_dir / "narration_metadata.json").write_text(json.dumps(audio_info, indent=2))
        emit("log", "probe_audio",
             f"Audio: {audio_info['duration']:.2f}s, {audio_info['codec']}, {audio_info['sample_rate']}Hz")

        # ── 10. render slides ─────────────────────────────────────────────────
        pdf_for_render = ws.input / "source.pdf"
        if needs_conversion(ws_prs_path):
            emit("progress", "render_slides",
                 f"Converting {ws_prs_path.suffix.upper()} → PDF…", 48)
            pdf_for_render = convert_to_pdf(ws_prs_path, ws.input)
            emit("log", "render_slides", f"Converted: {pdf_for_render.name}")

        emit("progress", "render_slides", "Rendering slides…", 52)
        slides_manifest = render_pdf_slides(pdf_for_render, ws.slides_dir)
        emit("log", "render_slides",
             f"Rendered {slides_manifest['page_count']} slides at {slides_manifest['dpi']} DPI")

        # ── 10b. CTA overlay on last slide ────────────────────────────────────
        if cta_overlay_text:
            emit("progress", "render_slides", "Adding CTA overlay to last slide…", 55)
            from video_pipeline.pdf_render import add_cta_overlay
            last_slide = Path(slides_manifest["slides"][-1]["path"])
            try:
                add_cta_overlay(last_slide, cta_overlay_text)
                emit("log", "render_slides", f"CTA overlay added: {cta_overlay_text[:60]}")
            except Exception as e:
                emit("warning", "render_slides", f"CTA overlay skipped: {e}")

        # ── 11. build timing ──────────────────────────────────────────────────
        slide_count    = slides_manifest["page_count"]
        audio_duration = audio_info["duration"]
        counts_match   = len(tts_segments) == slide_count

        # Detect leading silent slides (e.g. a cover with no voiceover).
        # Count how many slides at the start have no TTS segment.
        voiced_slides = {seg["slide"] for seg in tts_segments}
        leading_silent_count = 0
        for _s in range(1, slide_count + 1):
            if _s in voiced_slides:
                break
            leading_silent_count += 1

        if leading_silent_count > 0:
            _cover_dur    = 2.5
            _silence_secs = leading_silent_count * _cover_dur
            _narration_with_cover = ws.audio_dir / "narration_with_cover.mp3"
            emit("progress", "build_timing",
                 f"Cover slide detected — prepending {_silence_secs:.1f}s silence…", 61)
            prepend_silence(cfg.ffmpeg_bin, narration_path, _silence_secs,
                            _narration_with_cover)
            narration_path = _narration_with_cover
            audio_info     = probe_audio(cfg.ffmpeg_bin, narration_path)
            audio_duration = audio_info["duration"]

        if excel_slides is not None and len(excel_slides) == slide_count and excel_has_timing:
            timing_mode_used = "excel"
            emit("progress", "build_timing",
                 "Building timing from Excel planned durations…", 62)
            timing = build_excel_timing(excel_slides, audio_duration)
        elif alignment and tts_segments and (counts_match or leading_silent_count > 0):
            if leading_silent_count > 0:
                timing_mode_used = "alignment+cover_silence"
                emit("progress", "build_timing",
                     f"Building timing (ElevenLabs alignment + {leading_silent_count} silent cover slide(s))…", 62)
                _offset = leading_silent_count * 2.5
                cover_timing = [
                    {"slide": s, "start": round((s - 1) * 2.5, 3), "duration": 2.5}
                    for s in range(1, leading_silent_count + 1)
                ]
                voiced_timing = build_alignment_timing(
                    alignment, tts_segments, audio_duration, start_offset=_offset
                )
                timing = cover_timing + voiced_timing
            else:
                timing_mode_used = "alignment"
                emit("progress", "build_timing", "Building timing (ElevenLabs alignment)…", 62)
                timing = build_alignment_timing(alignment, tts_segments, audio_duration)
        elif has_markers and counts_match:
            timing_mode_used = "markers"
            emit("progress", "build_timing", "Building timing (word-count markers)…", 62)
            timing = build_marker_timing(
                script_for_tts, audio_duration, slide_count,
                cfg.intro_seconds, cfg.outro_seconds,
            )
        elif leading_silent_count > 0:
            timing_mode_used = "cover_silence"
            emit("progress", "build_timing",
                 f"Building timing ({leading_silent_count} silent cover slide(s), 2.5s each)…", 62)
            timing = build_timing_with_cover_silence(
                tts_segments, slide_count, audio_duration, leading_silent_count
            )
        else:
            timing_mode_used = "equal"
            if has_markers and not counts_match:
                emit("warning", "build_timing",
                     f"Slide count ({slide_count}) ≠ segment count ({len(tts_segments)}) — using equal timing")
            emit("progress", "build_timing", "Building timing (equal)…", 62)
            timing = build_equal_timing(
                audio_duration, slide_count, cfg.intro_seconds, cfg.outro_seconds
            )

        save_timing(timing, ws.timing_dir)
        concat_path = ws.timing_dir / "ffmpeg_concat.txt"
        write_ffmpeg_concat(timing, ws.slides_dir, concat_path)
        emit("log", "build_timing",
             f"{slide_count} slides, {audio_duration:.2f}s audio, ~{audio_duration / slide_count:.1f}s/slide"
             f"  [{timing_mode_used}]")

        # ── 12. render silent video ───────────────────────────────────────────
        emit("progress", "render_video", "Rendering silent slide video…", 70)
        silent_path = ws.video_dir / "silent_slides.mp4"
        render_silent_video(cfg.ffmpeg_bin, concat_path, silent_path,
                            cfg.width, cfg.height, cfg.fps, cfg.background_color,
                            duration=audio_info["duration"])
        emit("log", "render_video", f"Silent video: {silent_path.name}")

        # ── 13. mux audio ─────────────────────────────────────────────────────
        emit("progress", "mux_audio", "Muxing audio…", 82)
        final_path = ws.video_dir / "final.mp4"
        mux_audio(cfg.ffmpeg_bin, silent_path, narration_path, final_path)
        emit("log", "mux_audio", "Audio muxed successfully")

        # ── 14. validate ──────────────────────────────────────────────────────
        emit("progress", "validate_video", "Validating final video…", 88)
        result = validate_video(cfg.ffmpeg_bin, final_path, audio_info["duration"],
                                cfg.width, cfg.height)
        try:
            extract_thumbnails(cfg.ffmpeg_bin, final_path,
                               ws.reports_dir / "thumbnails", result["probe"]["duration"])
        except Exception:
            pass
        if not result["passed"]:
            emit("warning", "validate_video", f"Validation issues: {result['issues']}")

        # ── 15. report ────────────────────────────────────────────────────────
        emit("progress", "write_report", "Writing report…", 92)
        report_path = ws.reports_dir / "validation.md"
        write_validation_report(
            out_path=report_path,
            script_path=script_path,
            pdf_path=cfg.presentation or ws_prs_path,
            voice_id=cfg.voice_id,
            audio_reused=cfg.audio is not None,
            slide_count=slides_manifest["page_count"],
            audio_duration=audio_info["duration"],
            video_probe=result,
            output_path=out_dir,
            warnings=[],
        )

        # ── 16. publish ───────────────────────────────────────────────────────
        emit("progress", "publish_outputs", "Publishing outputs…", 95)
        shutil.copy2(final_path,     out_dir / "final.mp4")
        shutil.copy2(narration_path, out_dir / "narration.mp3")
        shutil.copy2(report_path,    out_dir / "validation.md")
        if script_for_tts != script_path and script_for_tts.parent.resolve() != out_dir.resolve():
            shutil.copy2(script_for_tts, out_dir / script_for_tts.name)

        manifest_data["completed_at"] = datetime.now().isoformat()
        manifest_data["outputs"] = {
            "video":    str(out_dir / "final.mp4"),
            "audio":    str(out_dir / "narration.mp3"),
            "report":   str(out_dir / "validation.md"),
            "manifest": str(out_dir / "manifest.json"),
        }
        write_manifest(out_dir / "manifest.json", manifest_data)
        try:
            disp_out = str(out_dir.relative_to(Path.cwd()))
        except ValueError:
            disp_out = str(out_dir).replace(str(Path.home()), "~")
        emit("log", "publish_outputs", f"Output: {disp_out}")

        success = True
        emit("completed", "pipeline", f"Done! Output: {out_dir}", 100,
             {"output_dir": str(out_dir)})
        return manifest_data

    except Exception as exc:
        emit("failed", "pipeline", str(exc), data={"error": str(exc)})
        raise

    finally:
        if ws is not None:
            if success and not cfg.keep_temp:
                removed = ws.destroy()
                if not removed:
                    emit("warning", "cleanup", f"Could not remove temp workspace: {ws.root}")
            elif not success:
                emit("log", "cleanup", f"Kept workspace for debugging: {ws.root}")
