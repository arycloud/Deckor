from __future__ import annotations

import click
from dotenv import load_dotenv

load_dotenv()


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--excel",   "-e", default="", metavar="PATH", help="Excel data sheet (.xlsx) — auto-sources script, PDF and slide timing")
@click.option("--state",         default="", metavar="NAME", help="State name to process from campaign Excel (e.g. 'New York')")
@click.option("--script",  "-s", default="", metavar="PATH", help="Narration script (not needed when --excel is used)")
@click.option("--presentation", "--pdf", "-p", default="", metavar="PATH", help="Presentation PDF/PPTX (optional — auto-generated from script if omitted)")
@click.option("--audio",   "-a", default="", metavar="PATH", help="Existing audio file — skips ElevenLabs (pre-fills form)")
@click.option("--lang",         default="", metavar="LANG", help="Language: english/en (default) or urdu/ur")
@click.option("--speaker",      default="", metavar="NAME", help="Speaker name (e.g. faisal, asad) — loads key+voice from .env")
@click.option("--voice-id",     default="", metavar="ID",   help="ElevenLabs voice ID (overrides --speaker)")
@click.option("--voice-speed",  default=0.9, type=float,    help="ElevenLabs speed (0.7 slow – 1.2 fast, default 0.9)")
@click.option("--voice-stability", default=0.35, type=float,help="ElevenLabs stability (0=expressive, 1=flat, default 0.35)")
@click.option("--out",          default="", metavar="PATH", help="Output folder (pre-fills form)")
@click.option("--timing-mode",  default="equal",
              type=click.Choice(["equal", "markers", "elevenlabs_alignment"]),
              help="Slide timing mode (pre-fills form)")
@click.option("--auto-start",   is_flag=True, default=False,
              help="Start the pipeline immediately without waiting for Generate button")
@click.version_option("0.1.0", prog_name="deckor")
def main(excel, state, script, presentation, audio, lang, speaker, voice_id, voice_speed, voice_stability, out, timing_mode, auto_start) -> None:
    """Deckor — script/Excel + voice → MP4 video pipeline.

    Run with no arguments to open the interactive TUI.
    Pass options to pre-fill the form fields.

    \b
    Examples:
      deckor
      deckor --excel states.xlsx --state "New York" --speaker ryan
      deckor --excel data/video.xlsx --speaker asad
      deckor --script docs/script.md --speaker faisal --lang urdu
      deckor --script docs/script.md --pdf slides.pdf --audio narration.mp3
    """
    from video_pipeline.tui.app import DeckorApp

    prefill: dict[str, str] = {}
    if excel:        prefill["excel"]        = excel
    if state:        prefill["state"]        = state
    if script:       prefill["script"]       = script
    if presentation: prefill["presentation"] = presentation
    if audio:        prefill["audio"]        = audio
    if lang:         prefill["lang"]         = lang
    if speaker:      prefill["speaker"]      = speaker
    if voice_id:        prefill["voice_id"]        = voice_id
    if voice_speed != 0.9:  prefill["voice_speed"]  = str(voice_speed)
    if voice_stability != 0.35: prefill["voice_stability"] = str(voice_stability)
    if out:          prefill["out"]           = out
    if timing_mode:  prefill["timing_mode"]  = timing_mode

    app = DeckorApp(prefill=prefill, auto_start=auto_start)
    app.run()


if __name__ == "__main__":
    main()
