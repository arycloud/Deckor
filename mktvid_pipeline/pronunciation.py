from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class PronunciationFix:
    original: str
    replacement: str


@dataclass
class PronunciationResult:
    text: str
    fixes: list[PronunciationFix] = field(default_factory=list)


# ── URL rules — must run BEFORE acronym/word rules ────────────────────────────
# Hyphens between USMLE letters force ElevenLabs to pronounce each letter
# cleanly (dots caused occasional letter-merging or skipping).
# "alnafi" → "Al Nafay" so the URL is spoken correctly too.
_URL_PATHS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"alnafi\.com/usmle\b", re.IGNORECASE), "Al Nafeh dot com slash U.S.M.L.E."),
    (re.compile(r"alnafi\.com\b",        re.IGNORECASE), "Al Nafeh dot com"),
]

# ── Brand name ────────────────────────────────────────────────────────────────
# "Al Nafi" is pronounced "Al Nafeh" (short e at end, not "fee" or "fay").
_BRAND: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bAl[- ]Nafi\b", re.IGNORECASE), "Al Nafeh"),
]

# ── Silent-letter / tricky words ─────────────────────────────────────────────
# "mnemonics" — the leading M is silent; ElevenLabs voices the M.
_WORDS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bmnemonics\b", re.IGNORECASE), "nemonics"),
    (re.compile(r"\bmnemonic\b",  re.IGNORECASE), "nemonic"),
]

# ── Acronyms — letter-by-letter with hyphens ─────────────────────────────────
# Hyphens are the most reliable separator for ElevenLabs; dots caused
# inconsistent pronunciation (letters merged, doubled, or dropped).
_ACRONYMS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bUSMLE\b"),  "U.S.M.L.E."),
    (re.compile(r"\bMCQs\b"),   "M.C.Qs"),
    (re.compile(r"\bMCQ\b"),    "M.C.Q."),
    (re.compile(r"\bCDT\b"),    "C.D.T."),
    (re.compile(r"\bAIOps\b"),  "A.I. Ops"),
    (re.compile(r"\bCPD\b"),    "C.P.D."),
    (re.compile(r"\bMBBS\b"),   "M.B.B.S."),
    (re.compile(r"\bMD\b"),     "M.D."),
    (re.compile(r"\bCK\b"),     "C.K."),
]


def fix_pronunciation(text: str) -> PronunciationResult:
    fixes: list[PronunciationFix] = []
    result = text

    for ruleset in (_URL_PATHS, _BRAND, _WORDS, _ACRONYMS):
        for pattern, replacement in ruleset:
            for m in pattern.finditer(result):
                fixes.append(PronunciationFix(m.group(), replacement))
            result = pattern.sub(replacement, result)

    return PronunciationResult(text=result, fixes=fixes)
