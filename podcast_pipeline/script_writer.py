from __future__ import annotations

import hashlib
import json
from pathlib import Path

_SYSTEM_PROMPT = """\
You are an expert podcast script writer. Your job is to transform a written article \
into a compelling single-speaker podcast monologue.

Rules:
- Write in a natural, conversational tone — as if the host is speaking directly to listeners.
- No bullet points, headers, or lists. Pure flowing prose meant to be spoken aloud.
- Open with a strong hook that draws the listener in immediately.
- Weave the article's facts and arguments together into a smooth narrative.
- Use natural spoken-language transitions ("Now, here's the thing...", "And what's \
fascinating is...", "Think about it this way...").
- End with a clear takeaway or call to reflection — not a sales pitch.
- Target length: 600–900 words (roughly 4–6 minutes of audio at natural speaking pace).
- Do NOT add stage directions, sound cues, or music notes.
- Output ONLY the script text — no title, no labels, no preamble.\
"""


def _cache_key(article_text: str, title: str) -> str:
    content = f"{title}|||{article_text}"
    return hashlib.sha256(content.encode()).hexdigest()[:20]


def write_podcast_script(
    article_text: str,
    title: str,
    *,
    openai_api_key: str,
    model: str = "gpt-5.6-luna",
    cache_dir: Path | None = None,
) -> str:
    """Use OpenAI to rewrite an article as a podcast monologue script.

    Returns the script text. Results are cached by (title, article_text) hash
    to avoid duplicate API calls on re-runs.
    """
    cache_key = _cache_key(article_text, title)

    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / f"{cache_key}.json"
        if cache_file.exists():
            data = json.loads(cache_file.read_text())
            return data["script"]

    from openai import OpenAI

    client = OpenAI(api_key=openai_api_key)

    user_message = (
        f"Article title: {title}\n\n"
        f"Article content:\n{article_text}"
    )

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user",   "content": user_message},
        ],
        max_completion_tokens=1400,
    )

    script = response.choices[0].message.content or ""
    script = script.strip()

    if not script:
        raise RuntimeError("OpenAI returned an empty script — check your API key and quota.")

    if cache_dir is not None:
        cache_file.write_text(json.dumps({"script": script, "title": title}, indent=2))

    return script
