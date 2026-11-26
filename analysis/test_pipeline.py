"""
Tests for the Nightfall text pipeline.  Run from analysis/:  pytest -q

Two kinds:
  - BOOK tests need data/source.txt (gitignored, never committed). They
    skip automatically on a machine without it, e.g. a fresh clone.
  - UNIT tests use tiny made-up strings and always run.

The book is loaded once per test session (load_book_text() takes ~1s).
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

import chapters as ch

HERE = Path(__file__).resolve().parent
HAVE_BOOK = ch.SOURCE_TXT.exists()
needs_book = pytest.mark.skipif(not HAVE_BOOK,
                                reason="data/source.txt not present (gitignored)")


def _load_extractor():
    """01_extract.py starts with a digit, so it can't be a normal import."""
    spec = importlib.util.spec_from_file_location("extract", HERE / "01_extract.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def book():
    return ch.load_book_text()          # (text, chapters)


@pytest.fixture(scope="session")
def mentions(book):
    text, chapters = book
    extract = _load_extractor()
    chars_json = json.loads(extract.CHARS_JSON.read_text(encoding="utf-8"))
    rows, _, _ = extract.extract_mentions(text, chapters, chars_json)
    return rows, chars_json


# ---------------------------------------------------------------------------
# 1. Chapter regression
# ---------------------------------------------------------------------------

@needs_book
def test_44_chapters_in_order_each_starting_a_paragraph(book):
    text, chapters = book
    assert [c.number for c in chapters] == list(range(1, 45))
    offsets = [c.char_offset for c in chapters]
    assert offsets == sorted(set(offsets)), "offsets must strictly increase"
    for c in chapters:
        assert text[c.char_offset - 2:c.char_offset] == "\n\n", (
            f"chapter {c.number} doesn't start a paragraph: "
            f"{text[c.char_offset - 40:c.char_offset + 20]!r}")


# ---------------------------------------------------------------------------
# 2. Part boundaries
# ---------------------------------------------------------------------------

@needs_book
def test_parts_start_at_chapters_1_18_28(book):
    _, chapters = book
    first = {}
    for c in chapters:
        first.setdefault(c.part, c.number)
    assert first == {1: 1, 2: 18, 3: 28}
    # And part numbers never go backwards.
    parts = [c.part for c in chapters]
    assert parts == sorted(parts)


# ---------------------------------------------------------------------------
# 3. Known answers from the extractor
# ---------------------------------------------------------------------------

@needs_book
def test_renamed_or_absent_names_never_appear(book):
    """Names from the 1941 short story that the novel renamed or dropped."""
    import re
    text, _ = book
    extract = _load_extractor()
    chars_json = json.loads(extract.CHARS_JSON.read_text(encoding="utf-8"))
    for name in chars_json["renamed_or_absent"]["names"]:
        assert not re.search(r"\b" + re.escape(name) + r"\b", text), name


@needs_book
def test_faro_and_yimot_share_27_paragraphs(mentions):
    """The twin scientists hide out together; a stable co-occurrence anchor
    for Slice 2. Was 27 before and after the chapter split."""
    rows, _ = mentions
    faro = {m["paragraph_idx"] for m in rows if m["entity"] == "Faro"}
    yimot = {m["paragraph_idx"] for m in rows if m["entity"] == "Yimot"}
    assert len(faro & yimot) == 27


@needs_book
def test_every_mention_has_a_chapter_consistent_with_its_part(mentions, book):
    rows, _ = mentions
    _, chapters = book
    part_of = {c.number: c.part for c in chapters} | {0: 0}
    assert len(rows) == 4406
    for m in rows:
        assert part_of[m["chapter"]] == m["part"], m


@needs_book
def test_every_mention_word_falls_inside_its_chapter(mentions, book):
    """Word positions feed the chapter-columns viz; a mention outside its
    chapter's word range would be drawn off the bottom of its column."""
    rows, _ = mentions
    _, chapters = book
    by_no = {c.number: c for c in chapters}
    for m in rows:
        if m["chapter"] == 0:
            continue
        c = by_no[m["chapter"]]
        assert 0 <= m["word_idx"] - c.word_offset < c.word_count, m


def test_word_starts_skips_page_markers():
    text = "one two\n\n----- PAGE 7 -----\n\nthree"
    starts = ch.word_starts(text)
    assert [text[i:].split()[0] for i in starts] == ["one", "two", "three"]


# ---------------------------------------------------------------------------
# 4. split_at() unit cases
# ---------------------------------------------------------------------------

def test_split_at_leaves_existing_paragraph_starts_alone():
    text = "First para.\n\nSecond para."
    off = text.index("Second")
    new, offs = ch.split_at(text, [off])
    assert new == text and offs == [off]


def test_split_at_breaks_mid_paragraph_and_offsets_track_the_words():
    text = "end of chapter one. Start of chapter two. More. Start of three."
    targets = [text.index("Start of chapter two"), text.index("Start of three")]
    new, offs = ch.split_at(text, targets)
    assert new == ("end of chapter one.\n\nStart of chapter two. More."
                   "\n\nStart of three.")
    assert new[offs[0]:].startswith("Start of chapter two")
    assert new[offs[1]:].startswith("Start of three")


def test_split_at_offset_zero_is_untouched():
    new, offs = ch.split_at("Opening line.", [0])
    assert new == "Opening line." and offs == [0]


# ---------------------------------------------------------------------------
# 5. Fuzzy tolerance
# ---------------------------------------------------------------------------

SAMPLE = ("\n\n".join([
    "Some front matter here.",
    '"For the first time in my life," Athor said, "I find myself praying."',
    "Filler paragraph about the Observatory and the eclipse.",
    "This was Siferra 89's third day back at Saro University.",
]))


def test_typo_anchor_still_finds_the_right_spot():
    anchors = [(17, 1, '"For the first time in my life," Athos said'),   # Athos≠Athor
               (18, 2, "This was Sierra 89's third day back")]          # Sierra≠Siferra
    found = ch.locate_chapters(SAMPLE, anchors)
    assert SAMPLE[found[0][2]:].startswith('"For the first time')     # keeps opening quote
    assert SAMPLE[found[1][2]:].startswith("This was Siferra")


def test_nonsense_anchor_stops_with_a_clear_error():
    with pytest.raises(SystemExit, match="Check its line in chapter_starts.txt"):
        ch.locate_chapters(SAMPLE, [(1, 1, "purple elephants juggling quantum marmalade")])
