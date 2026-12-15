from __future__ import annotations

from pathlib import Path

OPENAI_MODEL = "gpt-4o-mini"

_LANG_NAMES: dict[str, str] = {
    "en": "English",
    "ur": "Urdu",
}


def translate_script(
    script_path: Path,
    target_lang: str,
    out_dir: Path,
    openai_api_key: str,
    model: str = OPENAI_MODEL,
) -> Path:
    """Translate a narration script to *target_lang* using GPT-4o mini.

    Preserves all [slide: N] markers and markdown headings exactly.
    Returns path to the translated script file (inside out_dir).
    """
    if not openai_api_key:
        raise PermissionError("OPENAI_API_KEY is not set — add it to your .env file")

    try:
        from openai import OpenAI
    except ImportError:
        raise ImportError("openai is required for translation: pip install openai")

    script_text = script_path.read_text(encoding="utf-8")
    lang_name   = _LANG_NAMES.get(target_lang, target_lang)

    client = OpenAI(api_key=openai_api_key)

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"You are a professional translator specialising in narration scripts.\n"
                        f"Translate the script to {lang_name}.\n\n"
                        "CRITICAL RULES:\n"
                        "1. Preserve every [slide: N] marker EXACTLY — do NOT translate them\n"
                        "2. Preserve markdown headings (lines starting with #) EXACTLY\n"
                        "3. Translate ONLY the spoken content text between markers\n"
                        "4. Do NOT add commentary, explanation, or preamble\n"
                        "5. Return ONLY the translated script"
                    ),
                },
                {"role": "user", "content": script_text},
            ],
            temperature=0.1,
        )
    except Exception as exc:
        msg = str(exc)
        if "insufficient_quota" in msg or "429" in msg:
            raise RuntimeError(
                "OpenAI quota exceeded — add credits at platform.openai.com/billing"
            ) from exc
        raise

    translated = (response.choices[0].message.content or "").strip()
    if not translated:
        raise RuntimeError("OpenAI returned an empty translation response")

    out_path = out_dir / f"script.translated.{target_lang}.md"
    out_path.write_text(translated, encoding="utf-8")
    return out_path
