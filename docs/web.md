# Web page

`clichefix export-web clichefix.html` writes one self-contained HTML file (about 90 KB): paste a draft, see the marked
places with the reason on hover, a 0-100 score and a table of the strongest hits. Open it by double-click or host it as a
static page. The repository root holds a ready-made copy, `clichefix.html` (a test fails when it is out of date), and
`start-clichefix.command` / `.bat` / `.sh` that build a fresh one and open it.

- **Nothing is uploaded.** The dictionary and a JavaScript port of the matcher and score formula are inside the file. The page
  has no network code and a Content-Security-Policy that forbids connections (`default-src 'none'`), so a browser would
  block any request it tried to make.
- Same dictionary, same formula, same modes (general, business, fiction, social, docs) as `clichefix check`.
- **Not included:** the whole-text detectors (sentence rhythm, vocabulary spread, paragraph shape), eras, `--disable` and
  `--allow`, the config file. The score on the page is therefore the dictionary part only and can be lower than the
  command line score for the same text.
- `\w` and `\b` are ASCII-only in JavaScript but Unicode-aware in Python, so a hit right next to an accented letter can
  differ. Not seen on the eval corpus.

Checked on 2026-12-10: all 350 corpus texts in all five modes, 1750 comparisons, 0 differences in score, hit count or word count (Python run with `--no-detectors`). `tests/test_export_web.py` runs the page's engine in Node (when installed) over the 350-text eval corpus in all five modes and
compares score, hit count and word count with the Python package.
