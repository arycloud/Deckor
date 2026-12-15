from __future__ import annotations

import re
from pathlib import Path

import click
from dotenv import load_dotenv

load_dotenv()


def _parse_range(s: str) -> tuple[int, int]:
    parts = s.split("-")
    if len(parts) != 2:
        raise click.BadParameter(f"Expected format N-M (e.g. 2-5), got: {s!r}")
    try:
        lo, hi = int(parts[0].strip()), int(parts[1].strip())
    except ValueError:
        raise click.BadParameter(f"Range values must be integers, got: {s!r}")
    if lo > hi:
        raise click.BadParameter(f"Range start must be ≤ end, got: {s!r}")
    return lo, hi


def _slug(text: str, maxlen: int = 40) -> str:
    """Turn a title or URL into a safe directory name."""
    s = re.sub(r"https?://[^/]+/", "", text)   # strip domain
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()
    return s[:maxlen] or "episode"


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
# ── input modes ──────────────────────────────────────────────────────────────
@click.option("--url",      "-u", default="", metavar="URL",
              help="Article URL — fetch, rewrite as podcast script, generate audio")
@click.option("--excel",    "-e", default="", metavar="PATH",
              help="Articles Excel workbook (.xlsx) — use with --all / --row / --rows")
@click.option("--all",      "all_rows", is_flag=True, default=False,
              help="(Excel mode) process all rows that have a Status hyperlink")
@click.option("--row",      "-r", default=None, type=int, metavar="N",
              help="(Excel mode) process a single row by its # value")
@click.option("--rows",     default="", metavar="N-M",
              help="(Excel mode) process a range of rows, e.g. --rows 1-3")
# ── voice ─────────────────────────────────────────────────────────────────────
@click.option("--speaker",  default="", metavar="NAME",
              help="Speaker name (e.g. asad, faisal) — loads key+voice from .env")
@click.option("--voice-id", default="", metavar="ID",
              help="ElevenLabs voice ID (overrides --speaker)")
@click.option("--voice-speed",       default=0.9,  type=float,
              help="TTS speed (0.7 slow – 1.2 fast, default 0.9)")
@click.option("--voice-stability",   default=0.35, type=float,
              help="TTS stability (0=expressive, 1=flat, default 0.35)")
# ── misc ──────────────────────────────────────────────────────────────────────
@click.option("--script-model", default="gpt-5.6-luna", metavar="MODEL",
              help="OpenAI model for script rewriting (default: gpt-5.6-luna)")
@click.option("--out",      "-o", default="", metavar="PATH",
              help="Output directory (default: outputs/podcast/)")
@click.version_option("0.1.0", prog_name="podcast")
def main(
    url: str,
    excel: str,
    all_rows: bool,
    row: int | None,
    rows: str,
    speaker: str,
    voice_id: str,
    voice_speed: float,
    voice_stability: float,
    script_model: str,
    out: str,
) -> None:
    """podcast — article URL or Excel → ElevenLabs podcast-style MP3.

    \b
    URL mode  (article URL → GPT rewrites as podcast script → audio):
      podcast --url https://example.com/article --speaker asad
      podcast --url https://example.com/article --speaker faisal --script-model gpt-5.6-luna

    \b
    Excel mode  (Google Doc linked in Status column → audio):
      podcast --excel articles.xlsx --all --speaker asad
      podcast --excel articles.xlsx --row 1 --speaker asad
      podcast --excel articles.xlsx --rows 2-4 --speaker faisal
    """
    from podcast_pipeline.runner import PodcastConfig, run_episode, run_url_episode

    # ── validate mutually exclusive modes ─────────────────────────────────────
    if url and excel:
        raise click.UsageError("Use either --url or --excel, not both.")
    if not url and not excel:
        raise click.UsageError("Provide either --url <URL> or --excel <PATH>.")

    out_dir = Path(out) if out else Path("outputs") / "podcast"
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        cfg = PodcastConfig(
            out_dir=out_dir,
            speaker=speaker,
            voice_id=voice_id,
            elevenlabs_speed=voice_speed,
            elevenlabs_stability=voice_stability,
            script_model=script_model,
        )
    except ValueError as exc:
        raise click.ClickException(str(exc))

    # ── URL mode ──────────────────────────────────────────────────────────────
    if url:
        if any([all_rows, row is not None, bool(rows)]):
            raise click.UsageError("--all / --row / --rows are for Excel mode only.")
        try:
            audio = run_url_episode(cfg, url, out_name=_slug(url))
        except Exception as exc:
            raise click.ClickException(str(exc))
        click.echo(f"\nDone.  →  {audio.resolve()}")
        return

    # ── Excel mode ────────────────────────────────────────────────────────────
    from podcast_pipeline.excel_reader import read_podcast_excel, filter_rows

    selections = sum([all_rows, row is not None, bool(rows)])
    if selections == 0:
        all_rows = True
    elif selections > 1:
        raise click.UsageError("Use only one of --all, --row, or --rows.")

    rows_range: tuple[int, int] | None = _parse_range(rows) if rows else None

    excel_path = Path(excel)
    if not excel_path.exists():
        raise click.BadParameter(f"File not found: {excel_path}", param_hint="--excel")

    click.echo(f"Reading Excel: {excel_path}")
    all_article_rows = read_podcast_excel(excel_path)
    if not all_article_rows:
        raise click.ClickException("No rows with a Status hyperlink found in the Excel.")

    selected = filter_rows(all_article_rows, row=row, rows_range=rows_range)
    click.echo(
        f"Found {len(all_article_rows)} ready rows — "
        f"processing {len(selected)}: "
        + ", ".join(f"#{r.row_num}" for r in selected)
    )

    failed: list[tuple[int, str]] = []
    for article in selected:
        try:
            run_episode(cfg, article)
        except Exception as exc:
            click.echo(f"  [ERROR] episode {article.row_num}: {exc}", err=True)
            failed.append((article.row_num, str(exc)))

    click.echo(f"\nDone. Output: {out_dir.resolve()}")
    if failed:
        click.echo(f"  {len(failed)} episode(s) failed:", err=True)
        for num, msg in failed:
            click.echo(f"    episode {num}: {msg}", err=True)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
