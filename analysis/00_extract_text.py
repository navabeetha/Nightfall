"""
PDF -> plain text for the Nightfall analysis pipeline.

Two-pass strategy:
  Pass 1: try the PDF's embedded text layer via PyMuPDF.
  Pass 2: if the text layer is missing or garbled, OCR each page via
          macOS Vision (the ocrmac package).

Writes data/source.txt with per-page markers we can use to recover
chapter boundaries later.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
PDF_PATH = HERE / "data" / "source.pdf"
TXT_PATH = HERE / "data" / "source.txt"

PAGE_MARKER = "\n\n----- PAGE {n} -----\n\n"

# A page is "readable" if at least 80% of its non-whitespace characters
# are ASCII letters/punctuation. OCR garbage scores far lower.
READABLE_RATIO = 0.80


def readable_ratio(text: str) -> float:
    stripped = "".join(text.split())
    if not stripped:
        return 0.0
    good = sum(1 for c in stripped if c.isascii() and (c.isalnum() or c in ".,;:'\"!?-()"))
    return good / len(stripped)


def extract_via_text_layer(doc: pymupdf.Document) -> tuple[str, float]:
    """Return (full_text_with_markers, mean_readable_ratio)."""
    parts: list[str] = []
    ratios: list[float] = []
    for i, page in enumerate(doc, start=1):
        text = page.get_text("text")
        parts.append(PAGE_MARKER.format(n=i) + text)
        if text.strip():
            ratios.append(readable_ratio(text))
    mean_ratio = sum(ratios) / len(ratios) if ratios else 0.0
    return "".join(parts), mean_ratio


def extract_via_ocr(doc: pymupdf.Document) -> str:
    """OCR each page via macOS Vision."""
    try:
        from ocrmac import ocrmac
    except ImportError as e:
        print("ocrmac not installed; cannot OCR. Install with: pip install ocrmac", file=sys.stderr)
        raise

    parts: list[str] = []
    n_pages = len(doc)
    for i, page in enumerate(doc, start=1):
        pix = page.get_pixmap(dpi=300)
        img_bytes = pix.tobytes("png")
        results = ocrmac.OCR(img_bytes, language_preference=["en-US"]).recognize()
        # results is a list of (text, confidence, bbox) tuples
        page_text = "\n".join(r[0] for r in results)
        parts.append(PAGE_MARKER.format(n=i) + page_text)
        if i % 10 == 0 or i == n_pages:
            print(f"  OCR'd {i}/{n_pages} pages", file=sys.stderr)
    return "".join(parts)


def main() -> int:
    if not PDF_PATH.exists():
        print(f"Source PDF not found at {PDF_PATH}", file=sys.stderr)
        return 1

    print(f"Opening {PDF_PATH.name}...", file=sys.stderr)
    doc = pymupdf.open(PDF_PATH)
    n_pages = len(doc)
    print(f"  {n_pages} pages", file=sys.stderr)

    print("Pass 1: trying embedded text layer...", file=sys.stderr)
    text, ratio = extract_via_text_layer(doc)
    print(f"  mean readable ratio: {ratio:.2f}", file=sys.stderr)

    if ratio < READABLE_RATIO:
        print(f"  ratio < {READABLE_RATIO}, falling back to OCR...", file=sys.stderr)
        text = extract_via_ocr(doc)
    else:
        print("  text layer looks good, using as-is", file=sys.stderr)

    TXT_PATH.write_text(text, encoding="utf-8")
    print(f"Wrote {TXT_PATH} ({len(text):,} chars)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
