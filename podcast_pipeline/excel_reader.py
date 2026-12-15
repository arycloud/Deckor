from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class ArticleRow:
    row_num: int
    title: str
    tone: str
    cta: str
    doc_url: str   # Google Doc URL from Status cell hyperlink


def read_podcast_excel(path: Path) -> list[ArticleRow]:
    """Parse the articles Excel and return rows that have a Status hyperlink.

    Expects a header row containing '#', 'Article Title', 'Tone', 'CTA', 'Status'.
    Rows where the Status cell has no hyperlink (e.g. '🔲 To Do') are skipped.
    """
    try:
        import openpyxl
    except ImportError:
        raise ImportError("openpyxl is required: pip install openpyxl")

    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.worksheets[0]
    all_rows = list(ws.iter_rows(min_row=1))

    # Locate the header row by finding the cell whose value is exactly '#'
    header_idx: int | None = None
    for i, row in enumerate(all_rows):
        if str(row[0].value or "").strip() == "#":
            header_idx = i
            break
    if header_idx is None:
        raise ValueError("Cannot find header row with '#' in first column")

    headers = [str(c.value or "").strip().lower() for c in all_rows[header_idx]]

    def _col(*keywords: str) -> int:
        for kw in keywords:
            for i, h in enumerate(headers):
                if kw in h:
                    return i
        return -1

    num_col    = _col("#")
    title_col  = _col("article title", "title")
    tone_col   = _col("tone")
    cta_col    = _col("cta")
    status_col = _col("status")

    if any(c == -1 for c in [num_col, title_col, status_col]):
        raise ValueError(
            "Excel is missing required columns — need '#', 'Article Title', 'Status'"
        )

    rows: list[ArticleRow] = []
    for row in all_rows[header_idx + 1:]:
        num_cell = row[num_col] if num_col < len(row) else None
        if num_cell is None or num_cell.value is None:
            continue

        status_cell = row[status_col] if status_col < len(row) else None
        if status_cell is None or not status_cell.hyperlink:
            continue   # '🔲 To Do' or empty — skip

        title = str(row[title_col].value or "").strip() if title_col < len(row) else ""
        if not title:
            continue

        tone = str(row[tone_col].value or "").strip() if tone_col != -1 and tone_col < len(row) else ""
        cta  = str(row[cta_col].value  or "").strip() if cta_col  != -1 and cta_col  < len(row) else ""

        rows.append(ArticleRow(
            row_num=int(num_cell.value),
            title=title,
            tone=tone,
            cta=cta,
            doc_url=status_cell.hyperlink.target,
        ))

    return rows


def filter_rows(
    rows: list[ArticleRow],
    *,
    row: int | None = None,
    rows_range: tuple[int, int] | None = None,
) -> list[ArticleRow]:
    """Return a subset of rows based on --row / --rows selection.

    If neither is specified all rows are returned (--all behaviour).
    """
    if row is not None:
        matched = [r for r in rows if r.row_num == row]
        if not matched:
            available = [r.row_num for r in rows]
            raise ValueError(
                f"Row #{row} not found or has no hyperlink. Available: {available}"
            )
        return matched

    if rows_range is not None:
        lo, hi = rows_range
        matched = [r for r in rows if lo <= r.row_num <= hi]
        if not matched:
            raise ValueError(
                f"No rows with hyperlinks found in range {lo}–{hi}."
            )
        return matched

    return rows
