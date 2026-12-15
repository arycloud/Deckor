from __future__ import annotations

from pathlib import Path


def extract_pdf_text(pdf_path: Path) -> str:
    """Extract plain text from every page of a PDF, page-separated by blank lines."""
    import fitz  # PyMuPDF — already a project dependency

    doc = fitz.open(str(pdf_path))
    pages: list[str] = []
    for page in doc:
        text = page.get_text("text")
        if text.strip():
            pages.append(text.strip())
    doc.close()
    return "\n\n".join(pages)
