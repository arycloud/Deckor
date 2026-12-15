from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Replacement:
    original: str
    replacement: str
    context: str


@dataclass
class FilterResult:
    text: str
    replacements: list[Replacement] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return len(self.replacements) == 0


# Most specific forms first so substitutions don't partially overlap
_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bimmigrations\b",  re.IGNORECASE), "global mobility pathways"),
    (re.compile(r"\bimmigration\b",   re.IGNORECASE), "global mobility"),
    (re.compile(r"\bimmigrants\b",    re.IGNORECASE), "global professionals"),
    (re.compile(r"\bimmigrant\b",     re.IGNORECASE), "global professional"),
    (re.compile(r"\bimmigrating\b",   re.IGNORECASE), "relocating"),
    (re.compile(r"\bimmigrated\b",    re.IGNORECASE), "relocated"),
    (re.compile(r"\bimmigratory\b",   re.IGNORECASE), "relocation"),
    (re.compile(r"\bimmigrate\b",     re.IGNORECASE), "relocate"),
]


def filter_text(text: str) -> FilterResult:
    """Replace all banned words in *text* and return the cleaned text + a log of changes."""
    replacements: list[Replacement] = []
    result = text

    for pattern, replacement in _RULES:
        for m in pattern.finditer(result):
            start = max(0, m.start() - 40)
            end = min(len(result), m.end() + 40)
            ctx = "…" + result[start:end].replace("\n", " ") + "…"
            replacements.append(Replacement(m.group(), replacement, ctx))
        result = pattern.sub(replacement, result)

    return FilterResult(text=result, replacements=replacements)
