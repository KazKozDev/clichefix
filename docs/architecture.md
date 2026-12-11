# How it works

![How clichefix turns a text into a score: your text is prepared, checked against the dictionary and by whole-text detectors, added up into a score and a report](img/architecture.jpg)

## In five steps

1. **Prepare.** Code, block quotes and links are hidden, so they are never flagged.
2. **Match the dictionary.** 292 markers: words (with their forms), phrases and patterns. Each has a reason, a plainer wording, a weight and an evidence grade.
3. **Look at the whole text.** Eight detectors see what no single word shows: sentence rhythm, structure, repeats, vague wording, signs of a human writer.
4. **Add it up.** Weights are added per category, repeats cost a little more, and one formula gives a score from 0 to 100 ([scoring.md](scoring.md)).
5. **Report.** The score, a label and every flagged place with its reason and a replacement. From the report you can read it in the terminal, open an HTML page, get JSON, apply safe fixes or make a "do not use" list for your next prompt.

The command line, Python, the MCP server, the GitHub Action and pre-commit all call the same function, `analyze()`. The command line only reads arguments and prints.

The web page is the exception: it does not call Python. It has its own copy of the engine in JavaScript, and a test checks that both give the same numbers ([web.md](web.md)).

## Where things are

| In `src/clichefix/` | What it does |
|---|---|
| `dictionary.py`, `data/markers/` | loads and checks the markers |
| `context.py` | hides code, quotes and links |
| `matcher.py` | finds markers in the text, including word forms |
| `detectors/` | the whole-text checks ([detectors.md](detectors.md)) |
| `scoring.py`, `modes.py`, `eras.py` | turns findings into a score; weights by text type and model era |
| `report/` | terminal, HTML and JSON output |
| `fixer.py` | the safe fixes only |
| `antiprompt.py` | the "do not use these words" list |
| `api.py` | `analyze()`, the one entry point |
| `cli.py`, `mcp_server.py`, `export_web.py` | command line, MCP server, web page |

Perplexity is not part of `analyze`: it is a measuring tool for the evaluation ([detectors.md](detectors.md)).
