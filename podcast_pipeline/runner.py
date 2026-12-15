from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from podcast_pipeline.excel_reader import ArticleRow
from podcast_pipeline.gdoc_fetcher import fetch_gdoc_text
from video_pipeline.elevenlabs_client import generate_audio


def _tts(cfg: "PodcastConfig", text: str, audio_path: Path, log) -> dict:
    voice_settings = {
        "speed": cfg.elevenlabs_speed,
        "stability": cfg.elevenlabs_stability,
        "similarity_boost": cfg.elevenlabs_similarity_boost,
    }
    log("  generating audio …")
    meta = generate_audio(
        api_key=cfg.elevenlabs_api_key,
        voice_id=cfg.voice_id,
        text=text,
        out_path=audio_path,
        model=cfg.elevenlabs_model,
        output_format=cfg.elevenlabs_output_format,
        cache_dir=cfg.cache_dir,
        voice_settings=voice_settings,
        ffmpeg_bin=cfg.ffmpeg_bin,
        language_code="en",
    )
    size_mb    = meta.get("size_bytes", 0) / 1_000_000
    cached_str = " (cached)" if meta.get("cached") else ""
    chunks     = meta.get("chunk_count", 1)
    log(f"  audio ready   ({size_mb:.1f} MB, {chunks} chunk(s)){cached_str}  →  {audio_path}")
    return meta


@dataclass
class PodcastConfig:
    out_dir: Path
    speaker: str = ""
    voice_id: str = ""
    elevenlabs_api_key: str = field(
        default_factory=lambda: os.environ.get("ELEVENLABS_API_KEY", "")
    )
    openai_api_key: str = field(
        default_factory=lambda: os.environ.get("OPENAI_API_KEY", "")
    )
    ffmpeg_bin: Path = field(
        default_factory=lambda: Path(os.environ.get("FFMPEG_BIN", "ffmpeg"))
    )
    elevenlabs_model: str = "eleven_multilingual_v2"
    elevenlabs_output_format: str = "mp3_44100_128"
    elevenlabs_speed: float = 0.9
    elevenlabs_stability: float = 0.35
    elevenlabs_similarity_boost: float = 0.75
    script_model: str = "gpt-5.6-luna"
    cache_dir: Path = field(
        default_factory=lambda: Path(__file__).parent.parent / "cache" / "tts_podcast"
    )
    script_cache_dir: Path = field(
        default_factory=lambda: Path(__file__).parent.parent / "cache" / "podcast_scripts"
    )

    def __post_init__(self) -> None:
        if self.speaker:
            name = self.speaker.strip().upper()
            key = os.environ.get(f"ELEVENLABS_API_KEY_{name}", "")
            vid = os.environ.get(f"VOICE_ID_{name}", "")
            if not key:
                raise ValueError(
                    f"ELEVENLABS_API_KEY_{name} is not set — add it to .env"
                )
            if not vid:
                raise ValueError(
                    f"VOICE_ID_{name} is not set — add it to .env"
                )
            self.elevenlabs_api_key = key
            self.voice_id = vid

        if not self.elevenlabs_api_key:
            raise ValueError(
                "No ElevenLabs API key — use --speaker or set ELEVENLABS_API_KEY"
            )
        if not self.voice_id:
            raise ValueError(
                "No voice ID — use --speaker or --voice-id"
            )


def run_episode(
    cfg: PodcastConfig,
    article: ArticleRow,
    *,
    verbose: bool = True,
) -> Path:
    """Generate audio from a Google Doc (Excel pipeline). Returns path to the MP3."""
    ep_dir = cfg.out_dir / f"episode_{article.row_num:02d}"
    ep_dir.mkdir(parents=True, exist_ok=True)

    script_path = ep_dir / "script.txt"
    audio_path  = ep_dir / "audio.mp3"

    _log = print if verbose else (lambda *a, **k: None)
    _log(f"\n[episode {article.row_num:02d}] {article.title}")
    _log(f"  fetching Google Doc …")

    text = fetch_gdoc_text(article.doc_url)
    script_path.write_text(text, encoding="utf-8")
    _log(f"  script saved  ({len(text):,} chars)  →  {script_path}")

    _tts(cfg, text, audio_path, _log)
    return audio_path


def run_url_episode(
    cfg: PodcastConfig,
    url: str,
    *,
    out_name: str = "episode",
    verbose: bool = True,
) -> Path:
    """Fetch a public article URL, rewrite as podcast script, generate MP3.

    Pipeline:
      URL → trafilatura extract → OpenAI rewrite → ElevenLabs TTS → MP3
    """
    from podcast_pipeline.article_fetcher import fetch_article
    from podcast_pipeline.script_writer import write_podcast_script

    ep_dir = cfg.out_dir / out_name
    ep_dir.mkdir(parents=True, exist_ok=True)

    _log = print if verbose else (lambda *a, **k: None)

    # 1. fetch + extract article
    _log(f"\n[podcast] {url}")
    _log(f"  fetching article …")
    article = fetch_article(url)
    _log(f"  extracted  '{article.title}'  ({len(article.text):,} chars)")

    raw_path = ep_dir / "article_raw.txt"
    raw_path.write_text(article.text, encoding="utf-8")

    # 2. rewrite as podcast script
    if not cfg.openai_api_key:
        raise ValueError("OPENAI_API_KEY is not set — required for script rewriting")

    _log(f"  writing podcast script (OpenAI {cfg.script_model}) …")
    script = write_podcast_script(
        article_text=article.text,
        title=article.title,
        openai_api_key=cfg.openai_api_key,
        model=cfg.script_model,
        cache_dir=cfg.script_cache_dir,
    )

    script_path = ep_dir / "script.txt"
    script_path.write_text(script, encoding="utf-8")
    _log(f"  script ready  ({len(script):,} chars, ~{len(script.split()):,} words)  →  {script_path}")

    # 3. TTS
    audio_path = ep_dir / "audio.mp3"
    _tts(cfg, script, audio_path, _log)
    return audio_path
