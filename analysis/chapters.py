"""
Chapter boundaries for Nightfall — the single place that turns source.txt
into the text every downstream script works on.

WHY THIS EXISTS
  The PDF text has no chapter numbers, and the first paragraph of each
  chapter isn't indented. clean_text() uses indents to find paragraphs, so
  about 19 chapter openings got glued onto the previous chapter's last
  paragraph. That would make two characters in different chapters look like
  they share a paragraph, which corrupts Slice 2 co-occurrence.

  data/chapter_starts.txt holds the first ~10 words of each of the 44
  chapters, typed by hand from the physical book (Bantam, 1991). Those lines
  can have typos or UK spellings, so we FUZZY-match them to find each
  chapter, but the PDF text stays canonical. The typed words are only used to
  locate a chapter, never copied into the output.

WHAT IT DOES
  load_book_text() = clean_text(raw) + locate each chapter + force a
  paragraph break ("\\n\\n") at every chapter start that lacks one.
  Use it instead of calling clean_text() directly, so all scripts agree on
  char offsets and paragraph indices.

Offsets returned here are into the CHAPTER-SPLIT cleaned text, not raw
source.txt and not plain clean_text() output.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, asdict
from pathlib import Path

from rapidfuzz import fuzz

from text_utils import PAGE_MARKER_RE, clean_text

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
SOURCE_TXT = DATA / "source.txt"
CHAPTER_STARTS_TXT = DATA / "chapter_starts.txt"

# Part numbers match mentions.json's "part" field (0 = front matter).
PART_NUMBER = {"TWILIGHT": 1, "NIGHTFALL": 2, "DAYBREAK": 3}

# Below this fuzzy score we stop: the anchor probably points at the wrong spot.
# The lowest real score at creation (2026-11-26) was 93 (chapters 30 and 39,
# one missing or swapped word each).
MIN_SCORE = 85.0

# Search for each chapter within this many normalised chars after the previous
# chapter. The longest chapter is ~27k chars, so this is generous.
SEARCH_WINDOW = 120_000


@dataclass
class Chapter:
    number: int
    part: int
    char_offset: int      # start of chapter in the chapter-split cleaned text
    score: float          # fuzzy match score, 0-100
    opening: str          # first ~60 chars of the chapter, taken from the PDF text
    word_offset: int      # index of the chapter's first word in the whole book
    word_count: int       # words in this chapter (to the next chapter / end of text)


# ---------------------------------------------------------------------------
# Reading the hand-typed anchor file
# ---------------------------------------------------------------------------

def load_anchors(path: Path = CHAPTER_STARTS_TXT) -> list[tuple[int, int, str]]:
    """Parse chapter_starts.txt -> [(chapter_no, part_no, typed_words), ...].

    Section headers look like "## PART ONE — TWILIGHT"; the part is the
    last word. Lines starting with "#" (not "##") and blank lines are skipped.
    """
    anchors: list[tuple[int, int, str]] = []
    part = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            part = PART_NUMBER[line.split()[-1].upper()]
            continue
        if not line.strip() or line.startswith("#"):
            continue
        number, words = (s.strip() for s in line.split("|", 1))
        anchors.append((int(number), part, words))
    return anchors


# ---------------------------------------------------------------------------
# Fuzzy location
# ---------------------------------------------------------------------------

def _normalise(s: str) -> tuple[str, list[int]]:
    """Lowercase, reduce to letters/digits and single spaces.

    Also returns, for each output char, its index in the input. This lets a
    match position in normalised text map back to the real text. Dropping
    punctuation makes quote styles, dashes and OCR'd "~" irrelevant to
    matching.
    """
    out: list[str] = []
    idx: list[int] = []
    prev_space = True
    for i, ch in enumerate(s):
        c = ch.lower()
        if c.isalnum():
            out.append(c)
            idx.append(i)
            prev_space = False
        elif not prev_space:
            out.append(" ")
            idx.append(i)
            prev_space = True
    return "".join(out), idx


def _snap_to_start(text: str, offset: int) -> int:
    """Move a fuzzy hit to the real start of the chapter's first word.

    The alignment can land on a space or mid-word. Move forward to the next
    letter/digit, then move back over an opening quote so dialogue openings
    keep their '"'.
    """
    while offset < len(text) and not text[offset].isalnum():
        offset += 1
    while offset > 0 and text[offset - 1].isalnum():   # landed mid-word
        offset -= 1
    if offset > 0 and text[offset - 1] in "\"“'‘":
        offset -= 1
    return offset


def locate_chapters(text: str, anchors: list[tuple[int, int, str]]
                    ) -> list[tuple[int, int, int, float]]:
    """Find each anchor in `text`, in order. Returns [(no, part, offset, score)].

    Each search starts just after the previous chapter. This stops a short
    opening line from matching a similar sentence earlier in the book.
    """
    norm, idx = _normalise(text)
    found: list[tuple[int, int, int, float]] = []
    pos = 0
    for number, part, words in anchors:
        needle, _ = _normalise(words)
        needle = needle.strip()
        window = norm[pos:pos + SEARCH_WINDOW]
        al = fuzz.partial_ratio_alignment(needle, window)
        if al is None or al.score < MIN_SCORE:
            score = al.score if al else 0
            raise SystemExit(
                f"Chapter {number}: best match only {score:.1f} "
                f"(< {MIN_SCORE}). Check its line in chapter_starts.txt."
            )
        hit = pos + al.dest_start
        offset = _snap_to_start(text, idx[hit])
        found.append((number, part, offset, al.score))
        pos = hit + len(needle)
    return found


# ---------------------------------------------------------------------------
# Splitting + the public entry point
# ---------------------------------------------------------------------------

def split_at(text: str, offsets: list[int]) -> tuple[str, list[int]]:
    """Make sure every offset begins a paragraph; return (new_text, new_offsets).

    If an offset is mid-paragraph, the space before it becomes "\\n\\n". Later
    offsets shift as characters are inserted, so this works left to right
    and tracks the running shift.
    """
    pieces: list[str] = []
    new_offsets: list[int] = []
    shift = 0
    prev = 0
    for off in offsets:
        if text.startswith("\n\n", off - 2) or off == 0:
            pieces.append(text[prev:off])          # already a paragraph start
        else:
            head = text[prev:off].rstrip(" ")
            shift += 2 - (off - prev - len(head))  # +2 for "\n\n", minus stripped spaces
            pieces.append(head + "\n\n")
        new_offsets.append(off + shift)
        prev = off
    pieces.append(text[prev:])
    return "".join(pieces), new_offsets


_WORD_RE = re.compile(r"\S+")
_PAGE_MARKER_INLINE = re.compile(PAGE_MARKER_RE.pattern.strip("^$"), re.M)


def word_starts(text: str) -> list[int]:
    """Char offset of every word, in order. "Word" = run of non-space chars.

    Words inside "----- PAGE N -----" markers don't count: they're PDF
    artefacts, and there are ~300 of them (each would add 4 fake words).
    Use bisect on this list to turn any char offset into a word index.
    """
    markers = [(m.start(), m.end()) for m in _PAGE_MARKER_INLINE.finditer(text)]
    starts: list[int] = []
    mi = 0
    for m in _WORD_RE.finditer(text):
        while mi < len(markers) and markers[mi][1] <= m.start():
            mi += 1
        if mi < len(markers) and markers[mi][0] <= m.start() < markers[mi][1]:
            continue
        starts.append(m.start())
    return starts


def word_index(starts: list[int], offset: int) -> int:
    """Index of the word containing (or just before) char `offset`."""
    return max(0, bisect.bisect_right(starts, offset) - 1)


def load_book_text() -> tuple[str, list[Chapter]]:
    """source.txt -> (chapter-split cleaned text, 44 Chapter records)."""
    cleaned = clean_text(SOURCE_TXT.read_text(encoding="utf-8"))
    located = locate_chapters(cleaned, load_anchors())
    text, offsets = split_at(cleaned, [off for _, _, off, _ in located])
    starts = word_starts(text)
    word_offsets = [word_index(starts, off) for off in offsets]
    word_ends = word_offsets[1:] + [len(starts)]   # last chapter runs to the end
    chapters = [
        Chapter(number=no, part=part, char_offset=off, score=round(score, 1),
                opening=text[off:off + 60].split("\n")[0],
                word_offset=w0, word_count=w1 - w0)
        for (no, part, _, score), off, w0, w1
        in zip(located, offsets, word_offsets, word_ends)
    ]
    return text, chapters


def chapters_as_dicts(chapters: list[Chapter]) -> list[dict]:
    return [asdict(c) for c in chapters]


if __name__ == "__main__":
    # Quick look: python chapters.py
    text, chapters = load_book_text()
    for c in chapters:
        print(f"{c.number:>2}  part {c.part}  @{c.char_offset:>7,}  "
              f"score {c.score:5.1f}  {c.word_count:>5,} words  {c.opening!r}")
