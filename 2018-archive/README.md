# 2018 archive

The first version of this project, from 2017–2018. It was first pushed to GitHub on 16 April 2018.

- **`char_df_final.csv`** is the output of a Python script Neela wrote in 2018 to pull character and sun mentions out of the novel. It has one row per mention, with these columns:
  - `CHAP NO`: the chapter number;
  - `CHAR NAM`: the character or sun name;
  - `CHAR POS`: the position within the chapter.

  It has 4,097 rows.
- The data drove a visualisation built in **p5.js**. The results were shared as prints and as images in presentations, and were never published online.
- The 2018 script and the p5.js sketch aren't in this repo.

The current pipeline (`analysis/`) and viz (`viz/`) rebuild this from scratch:
- exact-match extraction;
- chapters located from the physical book;
- the **Chapters** tab, which uses the same chapter × position layout as the 2018 piece.

This folder is kept as it was, for comparison and as a record.
