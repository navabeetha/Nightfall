# Nightfall — Character Mention Analysis

**Live viz:** https://navabeetha.github.io/Nightfall/ (GitHub Pages, served straight from `main`; the root `index.html` forwards to `viz/slice1_overview.html`).

Exploratory analysis of character and sun mentions in Isaac Asimov & Robert Silverberg's *Nightfall* (1990).

## Status

Slice 0 (exact-match extractor) and Slice 1 (the two-tab viz) are done, and chapter boundaries are in.

Next:
1. Slice 2: co-occurrence (which characters appear in the same paragraphs).
2. Slice 3: the twin-pair symmetry check.
3. Later: the final infographic, a star field (after the cover art) that animates into the character/sun chart in Three.js. The SVG viz prepares for it.

This project began in 2017–2018: a Python extract plus a p5.js viz, shown in print and presentations. That work is preserved in `2018-archive/`. This repo continues it.

This project lives at `~/projects/Nightfall`. It started inside the portfolio repo and moved out, with its history, on 2026-11-26. The portfolio site still lists it as a project. Original plans: `~/.claude/plans/build-a-portfolio-website-partitioned-yao.md` (written for the portfolio) and `~/.claude/plans/okay-i-want-to-harmonic-sketch.md` (avenues of analysis).

## Layout

- `analysis/` — Python pipeline
  - `00_extract_text.py` — PDF → plain text (pymupdf with ocrmac fallback)
  - `text_utils.py` — `clean_text()`: reflows PDF line-wrapping into paragraphs
  - `chapters.py` — `load_book_text()`: clean text + chapter boundaries. **Every script should load the text through this**, so offsets agree
  - `01_extract.py` — exact-match entity mentions → `data/mentions.json` + `data/chapters.json`
  - `02_visualize.py` — bundles mentions + chapters + styling → `viz/data.js`
  - `data/` — gitignored raw inputs, plus derived metadata
    - `chapter_starts.txt` — first ~10 words of each of the 44 chapters, typed from the physical book. Only used to *locate* chapters (fuzzy match); the PDF text is canonical
- `2018-archive/` — the original 2018 mention extract (`char_df_final.csv`) and notes on it
- `viz/slice1_overview.html` — "Nightfall Analysis" page, hand-rolled SVG. A header has a light/dark toggle (dark by default) and an About dialog. A shared filter sidebar lists major characters (fixed order), minor characters (unticked by default), suns and themes. It has two tabs:
  - **Overview** (first tab, `#overview`): one column per chapter, words running down, sized to fit the window.
  - **Character Journeys** (`#journeys`): separate Characters / Suns / Themes charts across the whole book. Only ticked entities get a row.

  Open it directly in a browser.

## Run

```
cd analysis
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python 00_extract_text.py    # produces data/source.txt (once)
python chapters.py           # optional: print the 44 located chapters
python 01_extract.py         # produces data/mentions.json + data/chapters.json
python 02_visualize.py       # produces ../viz/data.js
open ../viz/slice1_overview.html
```

## Known text quirks

- The PDF has no chapter numbers, and chapter openings aren't indented, so `clean_text()` alone glues 18 of them onto the previous paragraph. `chapters.py` splits them back out.
- OCR misreads mean about 10 of 4,406 mentions are missed by exact matching (e.g. "Sheenin", "Fohimun", "Atbor"). Left as is for now.

## Tests

`cd analysis && pytest -q` runs `test_pipeline.py` (12 tests, under 1s):

1. **Chapters:** there are 44, numbered 1–44 in order, and each starts a new paragraph.
2. **Parts:** parts 1–3 start at chapters 1, 18 and 28.
3. **Known answers:** renamed/absent names have 0 hits. Faro and Yimot share 27 paragraphs. There are 4,406 mentions; each one's chapter matches its part, and its word position falls inside that chapter.
4. **`split_at()` unit cases:** existing paragraph starts are left alone, and mid-paragraph starts get split.
5. **Fuzzy tolerance:** typo'd anchors still find the right place, and nonsense anchors stop with a clear error.

The book-based tests skip automatically when `data/source.txt` is absent (it is gitignored), so a fresh clone runs only the unit tests.

## Source materials & provenance

- **Physical copy owned:** Bantam edition, September 1991 (paperback). Text matches the PDF; page numbers differ.
- **Digital working copy:** the analysis runs on a private digital copy of the 1990 Doubleday edition (`data/source.pdf` → `data/source.txt`). Both are gitignored and are never committed or published.
- **What gets published:** only derived data — mention counts, positions, co-occurrence, and the chapter-start index (`data/chapter_starts.txt`, ~10-word anchors used to locate chapter boundaries, since the PDF text carries no chapter numbers). No running text, no long excerpts, no cover art.
- Non-commercial, personal project (also shown in the portfolio).
