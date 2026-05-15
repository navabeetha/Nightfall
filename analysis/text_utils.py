"""
Text-cleanup utilities for the Nightfall extraction pipeline.

The raw output of 00_extract_text.py reflects the PDF's column wrapping:
hard newlines appear at end-of-column instead of end-of-paragraph.
clean_text() reflows that into proper paragraphs that downstream
mention-extraction can use.

Rules:
  - Lines starting with 4+ leading spaces begin a new paragraph
    (this is the PDF's paragraph indent).
  - A line ending in a closing quote that is immediately followed by
    a line starting with an opening quote is treated as a paragraph
    break (dialogue across speakers, sometimes loses the indent).
  - Page markers (----- PAGE N -----) are kept as their own paragraph
    so we can still translate char offsets back to PDF page numbers.
  - Within a paragraph, runs of 2+ spaces collapse to a single space
    (PDF text-justification artifacts).
"""

from __future__ import annotations

import re

PAGE_MARKER_RE = re.compile(r"^-+ PAGE \d+ -+$")
PARA_INDENT = "    "  # 4 spaces


def clean_text(raw: str) -> str:
    """Reflow PDF-extracted text into paragraphs separated by blank lines."""
    paragraphs: list[str] = []
    current: list[str] = []

    def flush() -> None:
        if current:
            joined = " ".join(s.strip() for s in current)
            joined = re.sub(r"  +", " ", joined)
            paragraphs.append(joined)
            current.clear()

    prev_line_stripped = ""
    for line in raw.split("\n"):
        stripped = line.strip()

        if not stripped:
            flush()
            prev_line_stripped = ""
            continue

        if PAGE_MARKER_RE.match(stripped):
            flush()
            paragraphs.append(stripped)
            prev_line_stripped = ""
            continue

        # Paragraph-break heuristics:
        is_indent_break = line.startswith(PARA_INDENT)
        is_dialogue_break = (
            prev_line_stripped.endswith('"')
            and stripped.startswith('"')
            and not is_indent_break
        )
        if (is_indent_break or is_dialogue_break) and current:
            flush()

        current.append(stripped)
        prev_line_stripped = stripped

    flush()
    return "\n\n".join(paragraphs)
