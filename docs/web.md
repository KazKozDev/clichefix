# Web page

A page that checks text in your browser. Nothing is uploaded.

## Open it

- **No terminal:** double-click `start-clichefix.command` (macOS), `start-clichefix.bat` (Windows) or run `./start-clichefix.sh` (Linux).
- **Ready-made file:** open `clichefix.html` from the repository root. It needs nothing else.
- **Your own copy:** `clichefix export-web clichefix.html` writes one self-contained file (about 150 KB). Open it by double-click or host it as a static page.

## What you see

One text box. Paste a draft and the page shows the score, the strongest places with the reason and a suggestion, and your text with every place highlighted.

| where | what |
|---|---|
| header | text type (auto-detected by default) and the **More** menu |
| under the text | **Fix** (invisible characters, `utm_*` links, stock-word swaps, with undo) and **Save** (HTML report, JSON, one-line summary) |
| under the score | a button that copies an instruction for an LLM |
| **More** | several files, compare two versions, settings, what is not on the page |
| **Settings** | model era, quotes, minimum weight, never-flag words, switched-off markers, kinds to count, whole-text signals, input as prose, commit message or source code |

Click a place in the list to find it in the text.

## Privacy

The dictionary and a JavaScript copy of the matcher are inside the file. The page has no network code, and a Content-Security-Policy (`default-src 'none'`) makes a browser block any request it tried to make.

## Same as the command line

Same dictionary, formula, text types and whole-text detectors (sentence rhythm, vocabulary spread, triads, paragraph shape, em-dash density, participial clauses, concreteness, plain-construction counter-signal) as `clichefix check`.

## Not on the page

These need models, an API key, your folders or git: spaCy grammar, the AI-text classifier, the predictability number, `rewrite`, `--diff-base`, `--baseline`, GitHub and SARIF output, the pre-commit hook, the Action, MCP, `init`, `export-vale`, your own dictionary folder and the config file.

## How it was checked

- **Checked on 2026-12-11:** all 390 corpus texts in 15 setting combinations, 5850 comparisons with the Python package: 0 differences in score, hit count, word count, whole-text signals, detected mode and the position of every hit.
- `tests/test_web_engine.py` repeats this on three sample texts and also compares fixes, word swaps, the LLM instruction, commit-message masking, mode detection, era dates and comment extraction. It runs the page's engine in Node and is skipped without Node. `tests/test_export_web.py` checks that the page makes no network calls and that every pattern compiles. A test also fails when `clichefix.html` is out of date.
- `\w`, `\b` and `\d` are ASCII-only in JavaScript and Unicode-aware in Python; the page rewrites them so accented letters behave as in Python.
- Python 3.12 sums floats with compensation and the page does too. On Python 3.11 a score that sits exactly on a threshold could differ.
- Source-code comments: for languages other than Python the page uses the same scanner as `--comments`. For Python it uses a simpler one (the command line uses `tokenize` and `ast`).
