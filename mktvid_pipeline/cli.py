"""mktvid — PDF script → Remotion motion-graphics MP4 pipeline."""
from __future__ import annotations

import json
import os
from pathlib import Path

import click
from dotenv import load_dotenv

load_dotenv()

VALID_FORMATS = ("auto", "primary", "shorts", "bumper", "explainer")
VALID_THEMES  = ("light_blue", "dark_green")


def _cli_handler(event: dict) -> None:
    t   = event["type"]
    msg = event.get("message", "")
    pct = event.get("percent")

    if t == "started":
        click.echo(f"\n  {msg}")
    elif t == "progress":
        pct_str = f"[{pct:3}%]" if pct is not None else "     "
        click.echo(f"  {pct_str}  {msg}")
    elif t == "log":
        click.echo(f"           {msg}")
    elif t == "warning":
        click.echo(f"  [WARN]   {msg}", err=True)
    elif t == "completed":
        click.echo(f"\n  Done.  {msg}")
    elif t == "failed":
        click.echo(f"\n  FAILED: {msg}", err=True)


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.argument("script_pdf", metavar="SCRIPT_PDF", default="")
# ── batch ───────────────────────────────────────────────────────────────────────
@click.option("--batch", "-b", default="", metavar="DIR",
              help="Process all PDFs in a folder (mutually exclusive with SCRIPT_PDF)")
# ── voice ───────────────────────────────────────────────────────────────────────
@click.option("--speaker",          default="", metavar="NAME",
              help="Speaker name (e.g. faisal) — loads key+voice-id from .env")
@click.option("--voice-id",         default="", metavar="ID",
              help="ElevenLabs voice ID (overrides --speaker)")
@click.option("--voice-speed",      default=0.88, type=float,
              help="TTS speed (0.7 slow – 1.2 fast, default 0.88)")
@click.option("--voice-stability",  default=0.15, type=float,
              help="TTS stability (0=expressive, 1=flat, default 0.15)")
@click.option("--voice-style",      default=0.45, type=float,
              help="TTS style exaggeration (0=neutral, 1=max, default 0.45)")
# ── video ───────────────────────────────────────────────────────────────────────
@click.option("--format", "vid_format", default="auto",
              type=click.Choice(VALID_FORMATS),
              help="Video format hint for scene count (default: auto)")
@click.option("--theme",            default="light_blue",
              type=click.Choice(VALID_THEMES),
              help="Visual theme (default: light_blue)")
@click.option("--lang",             default="english", metavar="LANG",
              help="Language: english (default) or urdu")
# ── assets ──────────────────────────────────────────────────────────────────────
@click.option("--intro",            default="", metavar="PATH",
              help="Intro animation clip to prepend (optional)")
@click.option("--outro",            default="", metavar="PATH",
              help="Outro animation clip to append (optional)")
# ── output ──────────────────────────────────────────────────────────────────────
@click.option("--out", "-o",        default="", metavar="PATH",
              help="Output directory (default: outputs/mktvid/<script-stem>/)")
@click.option("--skip-tts",         is_flag=True, default=False,
              help="Skip TTS generation (use existing audio files)")
@click.option("--config-only",      is_flag=True, default=False,
              help="Only generate scene config JSON, don't render")
@click.version_option("0.2.0", prog_name="mktvid")
def main(
    script_pdf: str,
    batch: str,
    speaker: str,
    voice_id: str,
    voice_speed: float,
    voice_stability: float,
    voice_style: float,
    vid_format: str,
    theme: str,
    lang: str,
    intro: str,
    outro: str,
    out: str,
    skip_tts: bool,
    config_only: bool,
) -> None:
    """mktvid — CDT marketing video: PDF script → Remotion motion-graphics → MP4.

    Provide either a single SCRIPT_PDF or --batch DIR to process a whole folder.
    Claude AI structures the script into animated scenes; ElevenLabs narrates each.

    \b
    Single:
      mktvid USMLE_CDT_primary.pdf --speaker faisal
      mktvid USMLE_CDT_shorts.pdf  --speaker faisal --format shorts

    \b
    Batch:
      mktvid --batch USMLE_CDT/ --speaker faisal
      mktvid --batch USMLE_CDT/ --speaker faisal --intro intro.mp4 --outro outro.mp4

    \b
    Config only (inspect before rendering):
      mktvid USMLE_CDT_primary.pdf --speaker faisal --config-only
    """
    if script_pdf and batch:
        raise click.UsageError("Provide either SCRIPT_PDF or --batch DIR, not both.")
    if not script_pdf and not batch:
        raise click.UsageError("Provide either SCRIPT_PDF or --batch DIR.")

    opts = dict(
        speaker=speaker, voice_id=voice_id,
        voice_speed=voice_speed, voice_stability=voice_stability, voice_style=voice_style,
        vid_format=vid_format, theme=theme, lang=lang,
        intro=intro, outro=outro,
        skip_tts=skip_tts, config_only=config_only,
    )

    if batch:
        _run_batch(batch, out, **opts)
    else:
        _run_single(script_pdf, out, **opts)


def _run_batch(folder: str, out: str, **opts) -> None:
    batch_dir = Path(folder)
    if not batch_dir.is_dir():
        raise click.BadParameter(f"Not a directory: {batch_dir}", param_hint="--batch")

    pdfs = sorted(batch_dir.glob("*.pdf"))
    if not pdfs:
        raise click.ClickException(f"No .pdf files found in: {batch_dir}")

    click.echo(f"\nBatch mode — {len(pdfs)} PDF(s) in {batch_dir}")
    for i, pdf in enumerate(pdfs, 1):
        click.echo(f"\n{'─'*62}")
        click.echo(f"  [{i}/{len(pdfs)}]  {pdf.name}")
        click.echo(f"{'─'*62}")
        pdf_out = (Path(out) / pdf.stem) if out else ""
        try:
            _run_single(str(pdf), str(pdf_out), **opts)
        except click.ClickException as exc:
            click.echo(f"  [ERROR] {pdf.name}: {exc.format_message()}", err=True)

    click.echo(f"\n{'═'*62}")
    click.echo(f"  Batch complete — {len(pdfs)} video(s) processed.")


def _run_single(
    script_pdf: str,
    out: str,
    speaker: str,
    voice_id: str,
    voice_speed: float,
    voice_stability: float,
    voice_style: float,
    vid_format: str,
    theme: str,
    lang: str,
    intro: str,
    outro: str,
    skip_tts: bool,
    config_only: bool,
) -> None:
    from mktvid_pipeline.assembler import assemble_final
    from mktvid_pipeline.pdf_extractor import extract_pdf_text
    from mktvid_pipeline.renderer import render_video
    from mktvid_pipeline.scene_builder import build_scene_config, save_config
    from mktvid_pipeline.tts_generator import generate_all_scenes
    from mktvid_pipeline.word_filter import filter_text

    pdf_path = Path(script_pdf)
    if not pdf_path.exists():
        raise click.ClickException(f"File not found: {pdf_path}")
    if pdf_path.suffix.lower() != ".pdf":
        raise click.ClickException(f"Expected a .pdf file, got: {pdf_path.suffix!r}")

    out_dir = Path(out) if out else Path("outputs") / "mktvid" / pdf_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)

    click.echo(f"\nmktvid  ←  {pdf_path.name}")

    # ── 1. extract PDF text ────────────────────────────────────────────────────
    click.echo("  [1/5] extracting text from PDF…")
    try:
        raw_text = extract_pdf_text(pdf_path)
    except Exception as exc:
        raise click.ClickException(f"Failed to read PDF: {exc}")

    if not raw_text.strip():
        raise click.ClickException(
            "No text extracted — PDF may be image-only. Export as text-selectable PDF."
        )

    # ── 2. word filter ─────────────────────────────────────────────────────────
    click.echo("  [2/5] word filter…")
    filtered = filter_text(raw_text)
    if filtered.replacements:
        for r in filtered.replacements:
            click.echo(f"    '{r.original}' → '{r.replacement}'  ({r.context[:60]})")
    else:
        click.echo("           clean — no restricted words.")

    # ── 3. scene config via Claude ─────────────────────────────────────────────
    config_path = out_dir / f"{pdf_path.stem}_scene_config.json"

    if config_path.exists() and not config_only:
        click.echo(f"  [3/5] scene config found → reusing {config_path.name}")
        config = json.loads(config_path.read_text(encoding="utf-8"))
    else:
        click.echo("  [3/5] building scene config via Claude…")
        anthropic_key = os.environ.get("ANTHROPIC_API_KEY", "")
        if not anthropic_key:
            raise click.ClickException(
                "ANTHROPIC_API_KEY not set — add it to .env"
            )
        try:
            config = build_scene_config(
                script_text=filtered.text,
                stem=pdf_path.stem,
                format_hint=vid_format,
                api_key=anthropic_key,
            )
        except Exception as exc:
            raise click.ClickException(f"Scene builder failed: {exc}")

        config["theme"] = theme
        save_config(config, config_path)
        click.echo(f"           {len(config['scenes'])} scenes → {config_path.name}")

    if config_only:
        click.echo(f"\n  Config written: {config_path}")
        return

    # ── 4. TTS per scene ───────────────────────────────────────────────────────
    audio_dir = out_dir / "audio"
    audio_dir.mkdir(exist_ok=True)

    # Resolve voice
    _voice_id = voice_id
    _api_key = os.environ.get("ELEVENLABS_API_KEY", "")
    if speaker:
        name = speaker.strip().upper()
        _voice_id = _voice_id or os.environ.get(f"VOICE_ID_{name}", "")
        _api_key = os.environ.get(f"ELEVENLABS_API_KEY_{name}", "") or _api_key
    if not _voice_id:
        raise click.ClickException(
            "No voice ID — set --speaker or --voice-id, and ensure VOICE_ID_<NAME> is in .env"
        )
    if not _api_key:
        raise click.ClickException(
            "No ElevenLabs API key — set ELEVENLABS_API_KEY or ELEVENLABS_API_KEY_<SPEAKER>"
        )

    if skip_tts:
        click.echo("  [4/5] TTS skipped (--skip-tts)")
    else:
        click.echo(f"  [4/5] generating TTS for {len(config['scenes'])} scenes…")
        try:
            config["scenes"] = generate_all_scenes(
                scenes=config["scenes"],
                voice_id=_voice_id,
                api_key=_api_key,
                audio_dir=audio_dir,
                fps=config.get("fps", 25),
                speed=voice_speed,
                stability=voice_stability,
                style=voice_style,
            )
        except Exception as exc:
            raise click.ClickException(f"TTS generation failed: {exc}")
        # Update config with resolved durationInFrames and audioFile
        save_config(config, config_path)
        click.echo("           TTS complete — config updated with audio timings.")

    # ── 5. Remotion render ─────────────────────────────────────────────────────
    click.echo("  [5/5] rendering with Remotion…")
    rendered_path = (out_dir / f"{pdf_path.stem}_rendered.mp4").resolve()
    try:
        rendered_path = render_video(config=config, audio_dir=audio_dir, out_path=rendered_path)
    except Exception as exc:
        raise click.ClickException(f"Remotion render failed: {exc}")

    # ── 6. assemble with intro/outro ───────────────────────────────────────────
    final_path = out_dir / f"{pdf_path.stem}.mp4"
    intro_path  = Path(intro)  if intro  else None
    outro_path  = Path(outro)  if outro  else None

    if intro_path or outro_path:
        click.echo("        assembling intro/outro…")
    try:
        assemble_final(
            main_video=rendered_path,
            out_path=final_path,
            intro=intro_path,
            outro=outro_path,
        )
    except Exception as exc:
        raise click.ClickException(f"Assembly failed: {exc}")

    total_s = sum(s["durationInFrames"] for s in config["scenes"]) / config.get("fps", 25)
    click.echo(f"\n  ✓  {final_path.name}  ({total_s:.1f}s core  →  {final_path})")


if __name__ == "__main__":
    main()
