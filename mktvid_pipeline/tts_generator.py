"""Generate ElevenLabs TTS audio per scene and compute frame durations."""
from __future__ import annotations

import struct
import wave
from io import BytesIO
from pathlib import Path

import httpx

from mktvid_pipeline.pronunciation import fix_pronunciation

_ELEVENLABS_BASE = "https://api.elevenlabs.io/v1"
_DEFAULT_MODEL = "eleven_multilingual_v2"
_DEFAULT_FORMAT = "mp3_44100_192"


def _mp3_duration_ms(data: bytes) -> int:
    """Estimate MP3 duration from bitrate header (fast approximation)."""
    # Find first sync word: 0xFF 0xE0 (or 0xFF 0xFB etc.)
    for i in range(min(len(data) - 4, 4096)):
        if data[i] == 0xFF and (data[i + 1] & 0xE0) == 0xE0:
            # Mpeg sync found — use file size / bitrate heuristic
            # Header byte 3 encodes bitrate
            bitrate_idx = (data[i + 2] >> 4) & 0xF
            bitrates = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0]
            bitrate_kbps = bitrates[bitrate_idx]
            if bitrate_kbps > 0:
                return int((len(data) * 8) / (bitrate_kbps * 1000) * 1000)
    # Fallback: assume 192 kbps
    return int((len(data) * 8) / (192 * 1000) * 1000)


def generate_scene_audio(
    scene_id: str,
    tts_text: str,
    voice_id: str,
    api_key: str,
    out_dir: Path,
    fps: int = 25,
    speed: float = 0.88,
    stability: float = 0.15,
    style: float = 0.45,
    similarity_boost: float = 0.75,
    model: str = _DEFAULT_MODEL,
    output_format: str = _DEFAULT_FORMAT,
    padding_seconds: float = 0.5,
) -> tuple[str, int]:
    """Generate TTS audio for one scene.

    Returns (audio_filename, duration_in_frames) where duration includes padding.
    The audio file is saved to out_dir/<scene_id>.mp3.
    """
    # Apply pronunciation fixes before sending to ElevenLabs
    pron = fix_pronunciation(tts_text)
    spoken_text = pron.text

    url = f"{_ELEVENLABS_BASE}/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload = {
        "text": spoken_text,
        "model_id": model,
        "output_format": output_format,
        "voice_settings": {
            "stability": stability,
            "similarity_boost": similarity_boost,
            "style": style,
            "speed": speed,
            "use_speaker_boost": True,
        },
    }

    with httpx.Client(timeout=120) as client:
        resp = client.post(url, headers=headers, json=payload)
        if not resp.is_success:
            raise RuntimeError(
                f"ElevenLabs API error {resp.status_code}: {resp.text[:300]}"
            )
        audio_bytes = resp.content

    filename = f"{scene_id}.mp3"
    audio_path = out_dir / filename
    audio_path.write_bytes(audio_bytes)

    # Estimate duration
    duration_ms = _mp3_duration_ms(audio_bytes)
    total_seconds = duration_ms / 1000 + padding_seconds
    duration_frames = max(int(total_seconds * fps), fps * 3)  # at least 3 seconds

    return filename, duration_frames


def generate_all_scenes(
    scenes: list[dict],
    voice_id: str,
    api_key: str,
    audio_dir: Path,
    fps: int = 25,
    speed: float = 0.88,
    stability: float = 0.15,
    style: float = 0.45,
) -> list[dict]:
    """Generate TTS for all scenes, mutate each scene with audioFile + durationInFrames.

    Returns the updated scenes list.
    """
    audio_dir.mkdir(parents=True, exist_ok=True)

    for scene in scenes:
        tts_text = scene.pop("ttsText", "").strip()
        if not tts_text:
            # No TTS text — keep existing durationInFrames or default to 5s
            scene.setdefault("durationInFrames", fps * 5)
            scene["audioFile"] = None
            continue

        filename, duration_frames = generate_scene_audio(
            scene_id=scene["id"],
            tts_text=tts_text,
            voice_id=voice_id,
            api_key=api_key,
            out_dir=audio_dir,
            fps=fps,
            speed=speed,
            stability=stability,
            style=style,
        )
        scene["audioFile"] = filename
        scene["durationInFrames"] = duration_frames

    return scenes
