# Web page

`clichefix export-web clichefix.html` writes one self-contained HTML file (about 150 KB): paste a draft, see the marked
places with the reason on hover, a 0-100 score and a table of the strongest hits. Open it by double-click or host it as a
static page. The repository root holds a ready-made copy, `clichefix.html` (a test fails when it is out of date), and
`start-clichefix.command` / `.bat` / `.sh` that build a fresh one and open it.

- **Nothing is uploaded.** The dictionary and a JavaScript port of the matcher and score formula are inside the file. The page
  has no network code and a Content-Security-Policy that forbids connections (`default-src 'none'`), so a browser would
  block any request it tried to make.
- Same dictionary, same formula, same modes (general, business, fiction, social, docs), same **whole-text detectors** (sentence
  rhythm, vocabulary spread, triads, paragraph shape, em-dash density, participial clauses, concreteness, plain-construction
  counter-signal) as `clichefix check`.
- **Layout:** one text box and, under the text, the score, the strongest places with the reason and a suggestion. The everyday
  controls are the text type and, once there is text, *Fix* and *Save* menus and a button that copies an instruction for an LLM.
  Everything else sits in *More*: several files, comparing two versions, settings, and what is not on the page.
- **What the page can do:** text type with auto-detection; model era (name or date); skipping block quotes or quoted passages;
  hide hits below a weight; count only some categories; switch off marker ids or categories; a never-flag word list; whole-text
  signals on or off; input as prose, as a git commit message (comment lines and trailers ignored) or as source code (only
  comments and docstrings are checked); open one file or several; fix invisible characters and `utm_*` links; swap stock words
  (with undo); the instruction for an LLM; compare two versions; an HTML report or JSON; click a place in the list to find it in the text.
- **Not on the page** (they need models, an API key, your folders or git): spaCy grammar analysis, the AI-text classifier,
  `rewrite`, `--diff-base`, `--baseline`, GitHub/SARIF output, the pre-commit hook, the Action, MCP, `init`, `export-vale`, your own
  dictionary folder and the config file. The page says so on its last tab.
- `\w`, `\b` and `\d` are ASCII-only in JavaScript and Unicode-aware in Python; the page rewrites them so accented letters
  behave as in Python. Python 3.12 sums floats with compensation and the page does too; on Python 3.11 a score that sits
  exactly on a threshold could differ.
- Source-code comments: for languages other than Python the page uses the same scanner as `--comments`; for Python it uses a
  simpler scanner (the command line uses `tokenize` and `ast`).

Checked on 2026-12-11: all 390 corpus texts (350 main + 40 fresh) in 15 setting combinations (five modes and auto, two eras, disable list, allow list, category filter, minimum weight, three quote settings, detectors off), 5850 comparisons: 0 differences in score, hit count, word count, whole-text signals, detected mode and the position of every hit. `tests/test_web_engine.py` repeats this on three sample texts and also compares the safe fixes, stock-word swaps, anti-prompt, commit-message masking, mode detection, era dates and comment extraction with the Python package; it runs the page's engine in Node and is skipped when Node is missing. `tests/test_export_web.py` checks that the page makes no network calls and that every pattern compiles.
