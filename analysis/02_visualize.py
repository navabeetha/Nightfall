"""
Slice 1 data bundler — packages mentions.json + characters.json metadata
into ../viz/data.js for the hand-rolled SVG viz to consume.

The viz HTML loads data.js as a <script src>, which sidesteps file:// CORS
restrictions on fetching JSON when the page is opened from disk.

Re-run this whenever:
  - 01_extract.py has been re-run (mentions or chapters changed)
  - characters.json colors / star points / sun brightness changed

The chart's visual code lives in ../viz/slice1_overview.html and can be
iterated on without touching this script.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
VIZ_DIR = HERE.parent / "viz"
DATA_JS_OUT = VIZ_DIR / "data.js"

# Visual styling per entity. Lives here rather than characters.json so that
# the data file stays a clean reference and styling stays a viz concern.
CHARACTER_STYLE = {
    # name        color        star points
    "Theremon":   ("#d2926d", 5),
    "Beenay":     ("#4e8db8", 6),
    "Siferra":    ("#8a9a5b", 7),
    "Sheerin":    ("#d96a8a", 8),
    "Athor":      ("#5a5a73", 9),
    "Folimun":    ("#9a5fcf", 11),
    "Mondior":    ("#6a3a8a", 11),  # twin role with Folimun
    "Yimot":      ("#66c2c2", 4),   # twin scientist with Faro
    "Faro":       ("#66a2c2", 4),   # twin scientist with Yimot
    "Balik":      ("#c4a050", 6),
    "Raissta":    ("#c89db0", 5),
    "Kelaritan":  ("#7ab37a", 10),
    # minor characters — fall through to defaults below
}
CHARACTER_DEFAULT_COLOR = "#aaaaaa"
CHARACTER_DEFAULT_POINTS = 5

# Canon-color-aligned palette for the suns.
SUN_COLOR = {
    "Onos":  "#f0c050",  # warm yellow
    "Dovim": "#c0432a",  # red-orange
    "Tano":  "#c8d8e8",  # white tinted cool
    "Sitha": "#d8e8d8",  # white tinted warm
    "Trey":  "#e8c8d0",  # white tinted pink
    "Patru": "#c8d0e8",  # white tinted blue
}

THEME_COLOR = {
    "Darkness":  "#1a1530",  # deep purple-black
    "Stars":     "#b5c5d5",  # pale silver
    "Nightfall": "#b04a20",  # burnt orange
    "Theptar":   "#3a8888",  # teal
}

PLACE_COLOR_DEFAULT = "#9aa0a6"
ORG_COLOR_DEFAULT = "#9aa0a6"


def load_chapters() -> tuple[list[dict], int]:
    """Chapters + total text length, as written by 01_extract.py.

    Reading chapters.json (not re-deriving from source.txt) means this
    script uses exactly the offsets the mentions were computed against.
    """
    data = json.loads((DATA / "chapters.json").read_text(encoding="utf-8"))
    return data["chapters"], data["total_chars"]


def main() -> int:
    chars_json = json.loads((DATA / "characters.json").read_text(encoding="utf-8"))
    mentions = json.loads((DATA / "mentions.json").read_text(encoding="utf-8"))
    chapters, total = load_chapters()
    first_of_part = {}
    for ch in chapters:
        first_of_part.setdefault(ch["part"], ch["char_offset"])
    p1, p2, p3 = (first_of_part[p] for p in (1, 2, 3))

    # Build per-tier entity catalog with styling baked in.
    from collections import Counter
    totals = Counter(m["entity"] for m in mentions)

    def char_entry(c: dict, tier: str) -> dict:
        color, points = CHARACTER_STYLE.get(
            c["name"], (CHARACTER_DEFAULT_COLOR, CHARACTER_DEFAULT_POINTS)
        )
        return {
            "name": c["name"],
            "kind": "character",
            "tier": tier,
            "color": color,
            "starPoints": points,
            "total": totals.get(c["name"], 0),
            "approx": c.get("approx_mentions", 0),
            "role": c.get("role", ""),
        }

    def sun_entry(s: dict) -> dict:
        return {
            "name": s["name"],
            "kind": "sun",
            "color": SUN_COLOR.get(s["name"], "#cccccc"),
            "apparentBrightness": s.get("book_apparent_brightness", 50),
            "canonColor": s.get("canon_color", ""),
            "total": totals.get(s["name"], 0),
            "approx": s.get("approx_mentions", 0),
            "role": s.get("role", ""),
        }

    def theme_entry(t: dict) -> dict:
        return {
            "name": t["name"],
            "kind": "theme",
            "color": THEME_COLOR.get(t["name"], "#888888"),
            "total": totals.get(t["name"], 0),
            "approx": t.get("approx_mentions", 0),
            "role": t.get("role", ""),
        }

    catalog = {
        "characters": (
            [char_entry(c, "primary")
             for c in chars_json.get("primary_characters", [])]
            + [char_entry(c, "secondary")
               for c in chars_json.get("secondary_characters", [])]
            + [char_entry(c, "minor")
               for c in chars_json.get("minor_characters", [])]
        ),
        "suns": [sun_entry(s) for s in chars_json.get("suns", [])],
        "themes": [theme_entry(t)
                   for t in chars_json.get("thematic_concepts", [])],
    }

    # Trim mention rows to only the fields the viz needs (smaller data.js).
    #   w = word position WITHIN its chapter (0 = chapter's first word);
    #       null for the 8 front-matter mentions (chapter 0).
    word_offset_of = {c["number"]: c["word_offset"] for c in chapters}
    slim_mentions = [
        {
            "e": m["entity"],
            "k": m["kind"],
            "o": m["char_offset_clean"],
            "p": m["part"],
            "g": m["paragraph_idx"],
            "c": m["chapter"],
            "w": (m["word_idx"] - word_offset_of[m["chapter"]]
                  if m["chapter"] else None),
        }
        for m in mentions
    ]

    parts = {
        "totalChars": total,
        "p1Start": p1,
        "p2Start": p2,
        "p3Start": p3,
        "names": {0: "Front matter", 1: "Twilight", 2: "Nightfall", 3: "Daybreak"},
    }

    js_payload = (
        "// Auto-generated by analysis/02_visualize.py — do not edit by hand.\n"
        f"const CATALOG = {json.dumps(catalog, indent=2)};\n\n"
        f"const PARTS = {json.dumps(parts, indent=2)};\n\n"
        f"const CHAPTERS = {json.dumps([{'n': c['number'], 'p': c['part'], 'o': c['char_offset'], 'words': c['word_count']} for c in chapters])};\n\n"
        f"const MENTIONS = {json.dumps(slim_mentions)};\n"
    )

    VIZ_DIR.mkdir(parents=True, exist_ok=True)
    DATA_JS_OUT.write_text(js_payload, encoding="utf-8")
    print(f"Wrote {DATA_JS_OUT}  "
          f"({len(slim_mentions):,} mentions, "
          f"{len(catalog['characters'])} chars, "
          f"{len(catalog['suns'])} suns, "
          f"{len(catalog['themes'])} themes)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
