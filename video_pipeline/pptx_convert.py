"""Convert .pptx / .ppt → PDF using LibreOffice headless."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

_SOFFICE_CANDIDATES = [
    # macOS app bundle
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    # Homebrew (Apple Silicon + Intel)
    "/opt/homebrew/bin/soffice",
    "/usr/local/bin/soffice",
    # Linux / PATH
    "soffice",
    "libreoffice",
]


def _find_soffice() -> str | None:
    for candidate in _SOFFICE_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
        found = shutil.which(candidate)
        if found:
            return found
    return None


def convert_to_pdf(pptx_path: Path, out_dir: Path) -> Path:
    """Convert *pptx_path* (.pptx/.ppt) to PDF inside *out_dir*.

    Returns the path to the generated PDF file.
    Raises RuntimeError if LibreOffice is not found or conversion fails.
    """
    soffice = _find_soffice()
    if soffice is None:
        raise RuntimeError(
            "LibreOffice is required to convert PPTX files but was not found.\n"
            "Install it with:  brew install --cask libreoffice\n"
            "Or download from: https://www.libreoffice.org/download/download-libreoffice/"
        )

    out_dir.mkdir(parents=True, exist_ok=True)

    result = subprocess.run(
        [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(pptx_path)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"LibreOffice conversion failed (exit {result.returncode}):\n"
            f"{result.stderr[-2000:]}"
        )

    pdf_path = out_dir / (pptx_path.stem + ".pdf")
    if not pdf_path.exists():
        raise RuntimeError(
            f"LibreOffice ran but output PDF not found: {pdf_path}\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )

    return pdf_path


SUPPORTED_EXTENSIONS = {".pptx", ".ppt", ".pdf"}


def is_presentation(path: Path) -> bool:
    return path.suffix.lower() in SUPPORTED_EXTENSIONS


def needs_conversion(path: Path) -> bool:
    return path.suffix.lower() in {".pptx", ".ppt"}
