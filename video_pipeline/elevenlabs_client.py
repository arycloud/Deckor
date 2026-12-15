from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import httpx

from video_pipeline.ffmpeg import probe_audio as _probe_audio_chunk

ELEVENLABS_BASE = "https://api.elevenlabs.io"
DEFAULT_MODEL = "eleven_multilingual_v2"
DEFAULT_FORMAT = "mp3_44100_128"

# ElevenLabs hard limit is 10 000 chars; stay comfortably below it.
MAX_CHARS = 9500


# ── helpers ───────────────────────────────────────────────────────────────────

def _request_hash(
    text: str,
    voice_id: str,
    model: str,
    output_format: str,
    language_code: str = "en",
    voice_settings: dict | None = None,
) -> str:
    settings_str = ""
    if voice_settings:
        # stable sort so key order doesn't matter
        settings_str = "|" + "&".join(f"{k}={v}" for k, v in sorted(voice_settings.items()))
    key = f"{voice_id}|{model}|{output_format}|{language_code}{settings_str}|{text}"
    return hashlib.sha256(key.encode()).hexdigest()[:20]


def _audio_ext(output_format: str) -> str:
    f = output_format.lower()
    if f.startswith("mp3"):  return ".mp3"
    if f.startswith("ogg"):  return ".ogg"
    if f.startswith("flac"): return ".flac"
    return ".mp3"


def _extract_detail(response: httpx.Response) -> str:
    try:
        body = response.json()
        detail = body.get("detail", body)
        if isinstance(detail, dict):
            return detail.get("message", str(detail))
        if isinstance(detail, str):
            return detail
        return str(detail)
    except Exception:
        return response.text[:500] or f"HTTP {response.status_code}"


def _parse_error(response: httpx.Response) -> None:
    code = response.status_code
    if code == 400:
        raise ValueError(f"ElevenLabs bad request: {_extract_detail(response)}")
    if code == 401:
        raise PermissionError("ElevenLabs: unauthorised — check ELEVENLABS_API_KEY")
    if code == 422:
        raise ValueError(f"ElevenLabs validation error: {_extract_detail(response)}")
    if code == 429:
        raise RuntimeError("ElevenLabs: rate limit exceeded — retry later")
    raise RuntimeError(f"ElevenLabs HTTP {code}: {_extract_detail(response)}")


def _stream_to_file(
    client: httpx.Client, url: str, headers: dict, payload: dict, out_path: Path,
) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with client.stream("POST", url, headers=headers, json=payload) as response:
        if not response.is_success:
            response.read()
            _parse_error(response)
        total = 0
        with open(out_path, "wb") as fh:
            for chunk in response.iter_bytes(chunk_size=8192):
                fh.write(chunk)
                total += len(chunk)
    return total


def _chunk_text(text: str) -> list[dict]:
    """Split *text* into ≤MAX_CHARS chunks at natural boundaries.

    Returns [{"text": str, "start_char": int}, ...].
    """
    if len(text) <= MAX_CHARS:
        return [{"text": text, "start_char": 0}]

    chunks: list[dict] = []
    pos = 0
    while pos < len(text):
        end = min(pos + MAX_CHARS, len(text))
        if end < len(text):
            best = -1
            # Prefer paragraph break, then sentence boundary
            for sep in ("\n\n", ".\n", ". ", "! ", "? ", "\n"):
                idx = text.rfind(sep, pos + MAX_CHARS // 3, end)
                if idx != -1:
                    best = idx + len(sep)
                    break
            if best == -1:
                best = end
            end = best

        chunk = text[pos:end].strip()
        if chunk:
            chunks.append({"text": chunk, "start_char": pos})
        pos = end

    return chunks


def _concat_mp3(ffmpeg_bin: Path, parts: list[Path], out_path: Path) -> None:
    """Stream-copy concatenate MP3 files with FFmpeg (no re-encode)."""
    lines = "\n".join(f"file '{p.resolve()}'" for p in parts)
    fd, tmp = tempfile.mkstemp(suffix=".txt")
    try:
        os.write(fd, lines.encode())
        os.close(fd)
        result = subprocess.run(
            [str(ffmpeg_bin), "-y", "-f", "concat", "-safe", "0",
             "-i", tmp, "-c", "copy", str(out_path)],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg audio concat failed:\n{result.stderr[-1000:]}")
    finally:
        os.unlink(tmp)


def _combine_alignments(parts: list[tuple[dict, float]]) -> dict:
    """Merge per-chunk alignments, offsetting each chunk's timestamps by its base time.

    parts: [(alignment_dict, base_time_seconds), ...]
    """
    chars: list = []
    starts: list[float] = []
    ends: list[float] = []
    for alignment, base in parts:
        chars.extend(alignment.get("characters", []))
        starts.extend(t + base for t in alignment.get("character_start_times_seconds", []))
        ends.extend(t + base for t in alignment.get("character_end_times_seconds", []))
    return {
        "characters": chars,
        "character_start_times_seconds": starts,
        "character_end_times_seconds": ends,
    }


# ── public API ────────────────────────────────────────────────────────────────

def generate_audio(
    api_key: str,
    voice_id: str,
    text: str,
    out_path: Path,
    model: str = DEFAULT_MODEL,
    output_format: str = DEFAULT_FORMAT,
    cache_dir: Path | None = None,
    voice_settings: dict | None = None,
    ffmpeg_bin: Path | None = None,
    language_code: str = "en",
) -> dict:
    """Generate or retrieve cached TTS audio from ElevenLabs.

    Long texts (>MAX_CHARS) are split into chunks automatically; *ffmpeg_bin*
    is required in that case to concatenate the chunk audio files.

    Returns a metadata dict: voice_id, model, output_format, request_hash,
    size_bytes, cached, chunk_count.
    """
    if not api_key:
        raise PermissionError("ELEVENLABS_API_KEY is not set — add it to your .env file")
    if not voice_id:
        raise ValueError("voice_id is required for ElevenLabs TTS")

    req_hash = _request_hash(text, voice_id, model, output_format, language_code, voice_settings)
    ext = _audio_ext(output_format)

    # ── cache check ──────────────────────────────────────────────────────────
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cached_audio = cache_dir / f"{req_hash}{ext}"
        cached_meta  = cache_dir / f"{req_hash}.json"
        if cached_audio.exists() and cached_audio.stat().st_size > 0:
            shutil.copy2(cached_audio, out_path)
            meta = json.loads(cached_meta.read_text()) if cached_meta.exists() else {}
            meta.update({"request_hash": req_hash, "cached": True})
            return meta

    # ── chunk if needed ──────────────────────────────────────────────────────
    chunks = _chunk_text(text)
    if len(chunks) > 1 and ffmpeg_bin is None:
        raise RuntimeError(
            f"Text is {len(text)} chars (limit {MAX_CHARS}); "
            "ffmpeg_bin is required to concatenate audio chunks."
        )

    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }

    def _gen_one(chunk_text: str, dest: Path) -> int:
        payload: dict = {"text": chunk_text, "model_id": model, "output_format": output_format}
        if voice_settings:
            payload["voice_settings"] = voice_settings
        url = f"{ELEVENLABS_BASE}/v1/text-to-speech/{voice_id}"
        with httpx.Client(timeout=httpx.Timeout(30.0, read=600.0)) as client:
            return _stream_to_file(client, url, headers, payload, dest)

    if len(chunks) == 1:
        size_bytes = _gen_one(chunks[0]["text"], out_path)
    else:
        tmp_dir = out_path.parent / f"_chunks_{req_hash}"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        try:
            parts: list[Path] = []
            total_bytes = 0
            for i, ch in enumerate(chunks):
                part_path = tmp_dir / f"chunk_{i:03d}{ext}"
                total_bytes += _gen_one(ch["text"], part_path)
                parts.append(part_path)
            _concat_mp3(ffmpeg_bin, parts, out_path)  # type: ignore[arg-type]
            size_bytes = total_bytes
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    meta = {
        "voice_id": voice_id,
        "model": model,
        "output_format": output_format,
        "request_hash": req_hash,
        "size_bytes": size_bytes,
        "cached": False,
        "chunk_count": len(chunks),
    }

    if cache_dir is not None:
        shutil.copy2(out_path, cache_dir / f"{req_hash}{ext}")
        (cache_dir / f"{req_hash}.json").write_text(json.dumps(meta, indent=2))

    return meta


def generate_audio_with_timestamps(
    api_key: str,
    voice_id: str,
    text: str,
    out_path: Path,
    model: str = DEFAULT_MODEL,
    output_format: str = DEFAULT_FORMAT,
    cache_dir: Path | None = None,
    voice_settings: dict | None = None,
    ffmpeg_bin: Path | None = None,
    language_code: str = "en",
) -> dict:
    """Like generate_audio() but returns ElevenLabs character-level alignment.

    Long texts are chunked; timestamps from each chunk are offset by the
    cumulative duration of all preceding chunks so the returned alignment
    covers the full text with correct absolute timestamps.

    The returned meta dict includes an 'alignment' key.
    """
    if not api_key:
        raise PermissionError("ELEVENLABS_API_KEY is not set — add it to your .env file")
    if not voice_id:
        raise ValueError("voice_id is required for ElevenLabs TTS")

    req_hash = _request_hash(text, voice_id, model, output_format, language_code, voice_settings)
    ext = _audio_ext(output_format)

    # ── cache check ──────────────────────────────────────────────────────────
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cached_audio = cache_dir / f"{req_hash}{ext}"
        cached_meta  = cache_dir / f"{req_hash}.json"
        cached_align = cache_dir / f"{req_hash}.alignment.json"
        if (cached_audio.exists() and cached_audio.stat().st_size > 0
                and cached_align.exists()):
            shutil.copy2(cached_audio, out_path)
            meta = json.loads(cached_meta.read_text()) if cached_meta.exists() else {}
            meta.update({
                "request_hash": req_hash,
                "cached": True,
                "alignment": json.loads(cached_align.read_text()),
            })
            return meta

    chunks = _chunk_text(text)
    if len(chunks) > 1 and ffmpeg_bin is None:
        raise RuntimeError(
            f"Text is {len(text)} chars (limit {MAX_CHARS}); "
            "ffmpeg_bin is required to concatenate audio chunks."
        )

    url = f"{ELEVENLABS_BASE}/v1/text-to-speech/{voice_id}/with-timestamps"
    headers = {"xi-api-key": api_key, "Content-Type": "application/json"}

    def _gen_one(chunk_text: str, dest: Path) -> tuple[int, dict]:
        payload: dict = {"text": chunk_text, "model_id": model, "output_format": output_format}
        if voice_settings:
            payload["voice_settings"] = voice_settings
        with httpx.Client(timeout=httpx.Timeout(30.0, read=600.0)) as client:
            response = client.post(url, headers=headers, json=payload)
            if not response.is_success:
                _parse_error(response)
            data = response.json()
        audio_bytes = base64.b64decode(data["audio_base64"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(audio_bytes)
        align = data.get("normalized_alignment") or data.get("alignment") or {}
        return len(audio_bytes), align

    if len(chunks) == 1:
        size_bytes, alignment = _gen_one(chunks[0]["text"], out_path)
    else:
        tmp_dir = out_path.parent / f"_chunks_{req_hash}"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        try:
            parts: list[Path] = []
            align_parts: list[tuple[dict, float]] = []
            total_bytes = 0
            base_time = 0.0
            for i, ch in enumerate(chunks):
                part_path = tmp_dir / f"chunk_{i:03d}{ext}"
                sz, align = _gen_one(ch["text"], part_path)
                total_bytes += sz
                parts.append(part_path)
                align_parts.append((align, base_time))
                # Advance base_time by the actual probed audio duration of this
                # chunk, not by the last alignment timestamp — the two differ by
                # any trailing silence ElevenLabs appends after the final word,
                # which would shift all subsequent chunk timestamps too early.
                base_time += _probe_audio_chunk(ffmpeg_bin, part_path)["duration"]
            _concat_mp3(ffmpeg_bin, parts, out_path)  # type: ignore[arg-type]
            size_bytes = total_bytes
            alignment = _combine_alignments(align_parts)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    meta = {
        "voice_id": voice_id,
        "model": model,
        "output_format": output_format,
        "request_hash": req_hash,
        "size_bytes": size_bytes,
        "cached": False,
        "chunk_count": len(chunks),
        "alignment": alignment,
    }

    if cache_dir is not None:
        shutil.copy2(out_path, cache_dir / f"{req_hash}{ext}")
        meta_no_align = {k: v for k, v in meta.items() if k != "alignment"}
        (cache_dir / f"{req_hash}.json").write_text(json.dumps(meta_no_align, indent=2))
        (cache_dir / f"{req_hash}.alignment.json").write_text(json.dumps(alignment, indent=2))

    return meta
