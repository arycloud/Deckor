from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

OPENAI_MODEL = "gpt-4o-mini"

_WORDS_PER_SECOND = 2.5   # average narration speaking pace (~150 wpm)

# ── system prompt (applies to every per-slide call) ───────────────────────────

_SYSTEM_PROMPT = """\
You are a professional scriptwriter for Al-Nafi, an EdTech platform specialising in AI, \
technology, and professional development courses.

You will be given the context of a full video and asked to write the narration for ONE slide only.

PLATFORM STYLE GUIDANCE:
- LinkedIn: professional, data-driven, credibility-first, B2B language
- YouTube (long-form, 6-12 min): detailed, structured, depth over brevity
- YouTube Shorts / TikTok (≤60 sec): hook in first 3 words, single punchy point
- Instagram Reels (30-45 sec): visual language, short punchy sentences
- Facebook: conversational, warm, accessible
- Default (unspecified): professional and conversational

STRICT RULES:
- Write ONLY the narration text for the requested slide — no [slide: N] prefix, no labels
- Hit the EXACT word count given (within ±5 words) — this maps directly to on-screen time
- Use natural, conversational spoken language — a voice actor will read this aloud
- Match the tone exactly as specified
- Do NOT use markdown bold/italic, bullet symbols, or heading markers
- Do NOT add stage directions, music cues, or [pause] annotations
- Do NOT add any preamble, commentary, or explanation — return ONLY the spoken words
- Write in the language specified\
"""


# ── helpers ────────────────────────────────────────────────────────────────────

def _words_for(duration_sec: float) -> int:
    return round(duration_sec * _WORDS_PER_SECOND)


def _slides_for(duration_sec: float) -> int:
    """Scale slide count with video length.

    Short (≤90 s):  3-5 slides   (~1 per 18 s)
    Medium (≤5 min): 5-10 slides  (~1 per 30 s)
    Long   (>5 min): 8-20 slides  (~1 per minute)
    """
    if duration_sec <= 90:
        return max(3, min(5, round(duration_sec / 18)))
    elif duration_sec <= 300:
        return max(5, min(10, round(duration_sec / 30)))
    else:
        return max(8, min(20, round(duration_sec / 60)))


def _slide_role(slide_num: int, num_slides: int) -> str:
    """Describe the narrative role of a slide so GPT writes appropriate content."""
    if slide_num == 1:
        return "opening hook — grab attention immediately with the local problem or pain point"
    if slide_num == num_slides:
        return "closing call-to-action — direct and urgent, tell the viewer exactly what to do next"
    midpoint = num_slides // 2
    if slide_num <= midpoint:
        return "problem depth — elaborate on the local issue with specifics, data, or relatable examples"
    return "solution — introduce Al-Nafi's answer, its benefits, and why it works for this audience"


def _parse_duration(length_str: str) -> float:
    """Parse strings like '60 sec', '45 sec', '9 min', '1:30' → seconds."""
    s = str(length_str).strip().lower()
    m = re.match(r"(\d+):(\d{2})", s)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    m = re.match(r"(\d+)\s*s(?:ec)?", s)
    if m:
        return float(m.group(1))
    m = re.match(r"([\d.]+)\s*min", s)
    if m:
        return float(m.group(1)) * 60
    m = re.match(r"^(\d+)$", s)
    if m:
        return float(m.group(1))
    raise ValueError(f"Cannot parse video length '{length_str}'")


def _slug(text: str) -> str:
    return re.sub(r"[^\w]+", "-", text.lower()).strip("-")


# ── public API ─────────────────────────────────────────────────────────────────

def generate_script(
    *,
    state_name: str,
    issues: str,
    solution: str,
    cta: str,
    tone: str,
    target_sec: float,
    platform: str = "",
    lang: str = "en",
    out_dir: Path,
    openai_api_key: str,
    model: str = OPENAI_MODEL,
) -> Path:
    """Generate a per-slide narration script from structured row data using GPT.

    Each slide is generated in a separate API call with its own word budget,
    ensuring the total audio length matches *target_sec* and every slide has
    proportional on-screen time.

    Slides are separated by a blank line so ElevenLabs inserts a natural pause
    at each slide boundary.

    Returns the path to the assembled script (out_dir / "script.<slug>.md").
    """
    if not openai_api_key:
        raise PermissionError("OPENAI_API_KEY is not set — add it to your .env file")

    try:
        from openai import OpenAI
    except ImportError:
        raise ImportError("openai is required for script generation: pip install openai")

    num_slides      = _slides_for(target_sec)
    total_words     = _words_for(target_sec)
    words_per_slide = round(total_words / num_slides)
    lang_label      = "English" if lang == "en" else "Urdu" if lang == "ur" else lang
    platform_str    = platform.strip() or "general"

    client = OpenAI(api_key=openai_api_key)

    # build every slide prompt up-front so all calls can fire in parallel
    def _build_prompt(slide_num: int) -> str:
        return (
            f"Video context\n"
            f"  State / location : {state_name}\n"
            f"  Platform         : {platform_str}\n"
            f"  Total duration   : {target_sec:.0f} seconds ({target_sec/60:.1f} min)\n"
            f"  Total slides     : {num_slides}\n"
            f"  Tone             : {tone}\n"
            f"  Language         : {lang_label}\n"
            f"  Local issue      : {issues}\n"
            f"  Al-Nafi solution : {solution}\n"
            f"  Call-to-action   : {cta}\n"
            f"\n"
            f"Write slide {slide_num} of {num_slides}\n"
            f"  Role       : {_slide_role(slide_num, num_slides)}\n"
            f"  Word count : {words_per_slide} words (±5) — STRICT\n"
            f"\n"
            "Write ONLY the spoken narration for this slide. No labels, no markers."
        )

    def _call_api(slide_num: int) -> tuple[int, str]:
        """Generate one slide; returns (slide_num, text) for ordered assembly."""
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user",   "content": _build_prompt(slide_num)},
                ],
                temperature=0.7,
                max_tokens=words_per_slide * 3,
            )
        except Exception as exc:
            msg = str(exc)
            if "insufficient_quota" in msg or "429" in msg:
                raise RuntimeError(
                    "OpenAI quota exceeded — add credits at platform.openai.com/billing"
                ) from exc
            raise

        text = (response.choices[0].message.content or "").strip()
        if not text:
            raise RuntimeError(f"OpenAI returned an empty response for slide {slide_num}")
        return slide_num, text

    # fire all slide requests simultaneously
    slide_texts: dict[int, str] = {}
    with ThreadPoolExecutor(max_workers=num_slides) as pool:
        futures = {pool.submit(_call_api, n): n for n in range(1, num_slides + 1)}
        for future in as_completed(futures):
            slide_num, text = future.result()  # re-raises any exception from the thread
            slide_texts[slide_num] = text

    # assemble in slide order; blank line → ElevenLabs natural pause
    script_text = "\n\n".join(
        f"[slide: {i}]\n{slide_texts[i]}" for i in range(1, num_slides + 1)
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"script.{_slug(state_name)}.md"
    out_path.write_text(script_text, encoding="utf-8")
    return out_path


def parse_length(length_str: str) -> float:
    """Public wrapper around _parse_duration — used by the batch pipeline."""
    return _parse_duration(length_str)
