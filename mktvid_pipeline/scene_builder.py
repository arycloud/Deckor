"""PDF script → structured VideoConfig via Claude API."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import anthropic

_SCENE_SYSTEM = (
    "You are a motion-graphics video director. "
    "Convert marketing scripts into structured JSON scene configs for a 9:16 vertical video. "
    "Output ONLY valid JSON — no markdown, no explanation, no code fences."
)

_SCENE_PROMPT = """\
Convert the following CDT marketing script into a Remotion video config JSON.

VIDEO FORMATS:
- primary   (20–30s)  → 4–5 scenes
- shorts    (10–15s)  → 2–3 scenes
- bumper    (5–7s)    → 1–2 scenes
- explainer (45–60s)  → 6–8 scenes

Detect the format from the script content/length, or use: {format_hint}
Script stem (use as id): {stem}

SCENE TYPES and their content schemas:
1. "stat"    — large animated number
   content: {{ "type":"stat", "prefix":"SAR", "value":32436, "suffix":"/month",
               "label":"Saudi Riyal", "context":"Avg. monthly salary",
               "pills":["📍 Saudi Arabia","🎓 USMLE Docs"] }}

2. "list"    — staggered card grid
   content: {{ "type":"list", "headline":"What you get",
               "items":[{{"title":"Live sessions","subtitle":"Weekly expert Q&A","icon":"👨‍🏫"}}] }}

3. "feature" — central icon + pill tags
   content: {{ "type":"feature", "icon":"🏥", "headline":"USMLE CDT",
               "pills":["📚 Step 1+2","💻 100% Online","🌍 Globally Recognized"],
               "subtext":"Mentor-led pathway" }}

4. "cta"     — big headline + bullets + URL
   content: {{ "type":"cta", "headline":"WANT IT ALL?", "subheadline":"Limited seats",
               "bullets":["Cost saving","Time saving","Globally recognized"],
               "ctaText":"alnafi.com/usmle" }}

SECTION TAGS (ALL CAPS):
"FOR PARENTS", "THE PROBLEM", "THE OPTION", "THE VALUE", "THE BENEFIT", "NEXT STEP"

RULES:
- durationInFrames = estimated TTS audio seconds × 25 + 12 frames padding
  (bumper: ~6s, shorts scenes: ~5s each, primary scenes: ~6–7s each)
- bottomCard: concise icon + bold title + brief subtitle per scene
- ttsText: the exact narration spoken for this scene only (short! match scene duration)
- Pronunciation in ttsText: "U.S.M.L.E." not "USMLE", "Al Nafeh" not "Al Nafi",
  "C.D.T." not "CDT", "nemonics" not "mnemonics", "M.C.Q." not "MCQ"
- NO female references — use gender-neutral or male examples
- NO word "immigration" — use "global career" or "international mobility" instead
- Use emojis in pills and icons, not in ttsText

OUTPUT JSON SCHEMA:
{{
  "id": "<stem>",
  "title": "<CDT display name>",
  "brand": "alnafi_international",
  "theme": "light_blue",
  "fps": 25,
  "width": 1080,
  "height": 1920,
  "scenes": [
    {{
      "id": "<scene-id>",
      "type": "<stat|list|feature|cta>",
      "sectionTag": "<SECTION TAG>",
      "durationInFrames": <int>,
      "ttsText": "<narration for this scene only>",
      "content": {{ ... }},
      "bottomCard": {{ "icon":"<emoji>", "title":"...", "subtitle":"..." }}
    }}
  ]
}}

SCRIPT:
{script}
"""


def build_scene_config(
    script_text: str,
    stem: str,
    format_hint: str = "auto",
    api_key: str = "",
) -> dict:
    """Call Claude API to convert script text into a VideoConfig dict."""
    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise ValueError(
            "ANTHROPIC_API_KEY not set — add it to .env or pass api_key argument"
        )

    client = anthropic.Anthropic(api_key=api_key)
    prompt = _SCENE_PROMPT.format(
        stem=stem,
        format_hint=format_hint,
        script=script_text.strip(),
    )

    response = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=4096,
        system=_SCENE_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.content[0].text.strip()

    # Strip stray markdown fences if the model added them
    raw = re.sub(r"^```[a-z]*\s*", "", raw, flags=re.MULTILINE)
    raw = re.sub(r"\s*```$", "", raw, flags=re.MULTILINE)
    raw = raw.strip()

    try:
        config = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Claude returned invalid JSON: {exc}\n\nRaw output:\n{raw[:800]}"
        ) from exc

    # Enforce required top-level fields
    config.setdefault("id", stem)
    config.setdefault("fps", 25)
    config.setdefault("width", 1080)
    config.setdefault("height", 1920)
    config.setdefault("theme", "light_blue")
    config.setdefault("brand", "alnafi_international")

    return config


def save_config(config: dict, out_path: Path) -> None:
    out_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
