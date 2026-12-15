from __future__ import annotations

import json
import re
from pathlib import Path

import fitz  # PyMuPDF


# CTA bar colour: deep blue #1565C0 as (R, G, B) 0-1 floats
_BAR_RGB = (21 / 255, 101 / 255, 192 / 255)
_BAR_FILL_OPACITY = 0.93


def _clean_cta(text: str) -> str:
    # Remove parenthetical notes like (Book a consult) and surrounding quotes
    text = re.sub(r"\s*\([^)]*\)", "", text)
    # Strip curly and straight quotes: “ ” ‘ ’ and ASCII ' "
    text = text.strip('“”‘’\'"')
    return text.strip()


def add_cta_overlay(slide_path: Path, cta_text: str) -> None:
    """Overlay a CTA bar at the bottom of slide_path in-place using PyMuPDF.

    Draws a coloured rectangle and centred white text directly on the PNG.
    No FFmpeg drawtext needed. Preserves the original pixel resolution exactly.
    """
    cta_text = _clean_cta(cta_text)
    if not cta_text:
        return

    # Get original pixel dimensions before opening as document
    pix_orig = fitz.Pixmap(str(slide_path))
    px_w, px_h = pix_orig.width, pix_orig.height
    del pix_orig

    # Open PNG as a one-page fitz document
    doc = fitz.open(str(slide_path))
    page = doc[0]
    pt_w = page.rect.width
    pt_h = page.rect.height

    # Scale factor: pixels per point (to re-render at original size)
    scale = px_w / pt_w

    # Draw coloured bar across the bottom 11% of the slide
    bar_h_pt = pt_h * 0.11
    bar_rect = fitz.Rect(0, pt_h - bar_h_pt, pt_w, pt_h)

    shape = page.new_shape()
    shape.draw_rect(bar_rect)
    shape.finish(fill=_BAR_RGB, fill_opacity=_BAR_FILL_OPACITY, color=None)
    shape.commit()

    # Insert centred white text inside the bar
    font_size_pt = pt_h * 0.04  # 4% of slide height
    page.insert_textbox(
        bar_rect,
        cta_text,
        fontsize=font_size_pt,
        color=(1.0, 1.0, 1.0),  # white
        align=1,                 # 1 = centre
    )

    # Re-render at exact original pixel resolution and overwrite
    pix_out = page.get_pixmap(matrix=fitz.Matrix(scale, scale))
    pix_out.save(str(slide_path))
    doc.close()


def render_pdf_slides(pdf_path: Path, out_dir: Path, dpi: int = 192) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(pdf_path))
    page_count = len(doc)
    images: list[dict] = []

    mat = fitz.Matrix(dpi / 72, dpi / 72)

    for i, page in enumerate(doc):
        png_path = out_dir / f"slide-{i + 1:03d}.png"
        pix = page.get_pixmap(matrix=mat, alpha=False)
        pix.save(str(png_path))
        images.append(
            {
                "index": i + 1,
                "path": str(png_path),
                "width": pix.width,
                "height": pix.height,
            }
        )

    doc.close()

    manifest = {"page_count": page_count, "dpi": dpi, "slides": images}
    (out_dir.parent / "slides_manifest.json").write_text(
        json.dumps(manifest, indent=2)
    )

    return manifest
