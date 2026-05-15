# Nightfall — Character Mention Analysis

Exploratory analysis of character and sun mentions in Isaac Asimov & Robert Silverberg's *Nightfall* (1990).

## Status

Phase 1: setup & text intake. See `/Users/Neela/.claude/plans/build-a-portfolio-website-partitioned-yao.md` for the full plan.

## Layout

- `analysis/` — Python pipeline and Jupyter notebook
  - `00_extract_text.py` — PDF → plain text (pymupdf with ocrmac fallback)
  - `01_extract.py` — text → `mentions.json` (regex + fuzzy-match cleanup)
  - `02_explore.ipynb` — exploratory notebook (the deliverable for this round)
  - `data/` — gitignored raw inputs, plus committed derived metadata
- `viz/` — Phase 4 placeholder

## Run

```
cd analysis
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python 00_extract_text.py    # produces data/source.txt
python 01_extract.py         # produces data/mentions.json
jupyter lab                  # open 02_explore.ipynb
```

## Source materials

Raw PDF and the OCR'd text are kept locally and gitignored. Only derived metadata (`mentions.json`, `fuzzy_matches.csv`) is committed.
