"""
Slice 0 extractor — exact-only mention extraction over Nightfall.

Reads:
  data/source.txt          — raw PDF text (page markers preserved)
  data/chapter_starts.txt  — hand-typed chapter anchors (via chapters.py)
  data/characters.json     — unified entity table

Writes:
  data/mentions.json     — one row per dedup'd mention:
      { entity, kind, tier?, alias_matched,
        char_offset_clean, paragraph_idx, part, chapter, word_idx }
      word_idx counts words from the start of the book (page markers excluded);
      subtract the chapter's word_offset for position within the chapter.
  data/chapters.json     — { total_chars, chapters: [{number, part,
        char_offset, score, opening}] }  (derived metadata, safe to commit)

"clean" offsets/paragraphs are into the CHAPTER-SPLIT cleaned text from
chapters.load_book_text(), not plain clean_text(). Chapter openings get
their own paragraph there (they're glued to the previous chapter otherwise).

Matching policy (Slice 0, locked):
  - Exact, case-sensitive, word-boundary regex per alias.
  - No fuzzy. If totals come in low vs. approx_mentions, fuzzy is Slice 0.5.
  - All entity kinds in one pass: character, sun, place, organization, theme.

Part boundaries = first chapter of each part (1, 18, 28). Before
2026-11-26 they came from the "TWILIGHT"/"DAYBREAK" headings; the difference
is only the heading line itself, which has no entity mentions.
"""

from __future__ import annotations

import bisect
import json
import re
import sys
from pathlib import Path

from chapters import chapters_as_dicts, load_book_text, word_index, word_starts

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"

SOURCE_TXT = DATA / "source.txt"
CHARS_JSON = DATA / "characters.json"
CHAPTERS_OUT = DATA / "chapters.json"
MENTIONS_OUT = DATA / "mentions.json"


def build_entities(chars_json: dict) -> list[dict]:
    entities: list[dict] = []
    for c in chars_json.get("primary_characters", []):
        entities.append({"name": c["name"], "kind": "character",
                         "tier": "primary", "aliases": list(c["aliases"])})
    for c in chars_json.get("secondary_characters", []):
        entities.append({"name": c["name"], "kind": "character",
                         "tier": "secondary", "aliases": list(c["aliases"])})
    for c in chars_json.get("minor_characters", []):
        entities.append({"name": c["name"], "kind": "character",
                         "tier": "minor", "aliases": list(c["aliases"])})
    for s in chars_json.get("suns", []):
        entities.append({"name": s["name"], "kind": "sun",
                         "aliases": [s["name"]]})
    for p in chars_json.get("places", []):
        entities.append({"name": p["name"], "kind": "place",
                         "aliases": [p["name"]]})
    for o in chars_json.get("organizations", []):
        entities.append({"name": o["name"], "kind": "organization",
                         "aliases": [o["name"]]})
    for t in chars_json.get("thematic_concepts", []):
        entities.append({"name": t["name"], "kind": "theme",
                         "aliases": [t["name"]]})
    return entities


def extract_mentions(cleaned: str, chapters: list, chars_json: dict
                     ) -> tuple[list[dict], list[int], tuple[int, int, int]]:
    """Find every entity mention in `cleaned` (no file I/O, so tests can call it).

    Returns (mentions sorted by offset, paragraph start offsets,
    (part1_start, part2_start, part3_start)).
    """
    # Part boundaries = first chapter of each part.
    first_of_part = {}
    for ch in chapters:
        first_of_part.setdefault(ch.part, ch.char_offset)
    part1_start, part2_start, part3_start = (first_of_part[p] for p in (1, 2, 3))

    chapter_starts = [ch.char_offset for ch in chapters]

    def chapter_for(offset: int) -> int:
        """Chapter number for an offset; 0 = front matter before chapter 1."""
        i = bisect.bisect_right(chapter_starts, offset) - 1
        return chapters[i].number if i >= 0 else 0

    if not (part1_start < part2_start < part3_start):
        raise SystemExit(
            f"Part-boundary order is wrong: "
            f"p1={part1_start}, p2={part2_start}, p3={part3_start}"
        )

    def part_for(offset: int) -> int:
        if offset < part1_start:
            return 0
        if offset < part2_start:
            return 1
        if offset < part3_start:
            return 2
        return 3

    # Precompute paragraph starts for fast paragraph_idx lookup.
    para_starts: list[int] = [0]
    for m in re.finditer(r"\n\n", cleaned):
        para_starts.append(m.end())

    words = word_starts(cleaned)

    def paragraph_for(offset: int) -> int:
        return bisect.bisect_right(para_starts, offset) - 1

    # Run all aliases. Dedup overlapping matches per (entity, char_offset)
    # by keeping the LONGEST alias (so "Theremon 762" wins over "Theremon"
    # at the same offset).
    entities = build_entities(chars_json)
    by_key: dict[tuple[str, int], dict] = {}
    for ent in entities:
        for alias in ent["aliases"]:
            pattern = re.compile(r"\b" + re.escape(alias) + r"\b")
            for m in pattern.finditer(cleaned):
                offset = m.start()
                row = {
                    "entity": ent["name"],
                    "kind": ent["kind"],
                    "alias_matched": alias,
                    "char_offset_clean": offset,
                    "paragraph_idx": paragraph_for(offset),
                    "part": part_for(offset),
                    "chapter": chapter_for(offset),
                    "word_idx": word_index(words, offset),
                }
                if "tier" in ent:
                    row["tier"] = ent["tier"]
                key = (ent["name"], offset)
                if (key not in by_key
                        or len(alias) > len(by_key[key]["alias_matched"])):
                    by_key[key] = row

    mentions = sorted(by_key.values(), key=lambda r: r["char_offset_clean"])
    return mentions, para_starts, (part1_start, part2_start, part3_start)


def main() -> int:
    cleaned, chapters = load_book_text()
    chars_json = json.loads(CHARS_JSON.read_text(encoding="utf-8"))
    mentions, para_starts, (part1_start, part2_start, part3_start) = \
        extract_mentions(cleaned, chapters, chars_json)

    MENTIONS_OUT.write_text(json.dumps(mentions, indent=2), encoding="utf-8")
    CHAPTERS_OUT.write_text(json.dumps(
        {"_note": "Offsets are into chapters.load_book_text() output. "
                  "Generated by 01_extract.py; do not edit by hand.",
         "total_chars": len(cleaned),
         "chapters": chapters_as_dicts(chapters)},
        indent=2, ensure_ascii=False), encoding="utf-8")

    # --- Reporting / sanity checks ---
    print(f"Cleaned text: {len(cleaned):,} chars, {len(para_starts):,} paragraphs",
          file=sys.stderr)
    print(f"Part starts (cleaned offsets):  "
          f"P1={part1_start:,}  P2={part2_start:,}  P3={part3_start:,}",
          file=sys.stderr)
    print(f"Extracted {len(mentions):,} mentions; wrote {MENTIONS_OUT}",
          file=sys.stderr)
    low = [c.number for c in chapters if c.score < 95]
    print(f"Located {len(chapters)} chapters; wrote {CHAPTERS_OUT}"
          + (f"  (fuzzy score <95 for ch {low}: typed anchor differs a bit)"
             if low else ""), file=sys.stderr)

    # Per-entity totals vs approx_mentions
    from collections import Counter
    totals = Counter(m["entity"] for m in mentions)

    def report(label: str, items: list[dict]) -> None:
        print(f"\n{label}:", file=sys.stderr)
        for it in items:
            n = it["name"]
            a = it.get("approx_mentions", 0)
            e = totals.get(n, 0)
            diff = e - a
            flag = " "
            if a > 0:
                ratio = e / a
                if ratio < 0.8 or ratio > 1.2:
                    flag = "!"
            print(f"  {flag} {n:<14}  extracted={e:>5}  approx={a:>5}  "
                  f"diff={diff:+5}", file=sys.stderr)

    report("Primary characters", chars_json.get("primary_characters", []))
    report("Secondary characters", chars_json.get("secondary_characters", []))
    report("Minor characters", chars_json.get("minor_characters", []))
    report("Suns", chars_json.get("suns", []))
    report("Places", chars_json.get("places", []))
    report("Organizations", chars_json.get("organizations", []))
    report("Themes", chars_json.get("thematic_concepts", []))

    # Anti-test: renamed/absent names should be zero.
    print("\nAnti-test (renamed_or_absent — should all be 0):", file=sys.stderr)
    absent = chars_json.get("renamed_or_absent", {}).get("names", [])
    bad = 0
    for name in absent:
        pattern = re.compile(r"\b" + re.escape(name) + r"\b")
        n = len(pattern.findall(cleaned))
        flag = "!" if n > 0 else " "
        if n > 0:
            bad += 1
        print(f"  {flag} {name:<10}  {n} hits", file=sys.stderr)
    if bad:
        print(f"\nWARNING: {bad} renamed/absent names matched — investigate.",
              file=sys.stderr)

    # Hideout co-occurrence: Faro and Yimot in the same paragraph.
    faro_paras = {m["paragraph_idx"] for m in mentions if m["entity"] == "Faro"}
    yimot_paras = {m["paragraph_idx"] for m in mentions if m["entity"] == "Yimot"}
    both = faro_paras & yimot_paras
    print(f"\nFaro/Yimot co-paragraphs: {len(both)} "
          f"(Faro paras={len(faro_paras)}, Yimot paras={len(yimot_paras)})",
          file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
