# Usage, commands and settings

Everything the README leaves out. Short version: `pip install git+https://github.com/KazKozDev/clichefix`, then `clichefix check draft.txt`. The package is not on PyPI yet.

## Clean up a draft you wrote with ChatGPT or Claude

You used an LLM and the text sounds templated. Check it, look at the safe fixes, apply them, then edit the rest by hand.

```bash
clichefix check draft.txt                    # every flagged place, with a reason and a plainer wording
clichefix check draft.txt --diff             # show the safe fixes, change nothing
clichefix check draft.txt --fix              # apply them: invisible characters, no-break spaces, utm_* in links
clichefix check draft.md --fix-words --diff  # swap stock words for plain ones (leverage -> use)
```

To work in a browser instead, `clichefix export-web clichefix.html` writes one offline page that does the same. Without a terminal, see "Web page without a terminal" below.

## Stop LLM cliches from reaching your docs and pull requests

You want a check that runs without you. Locally:

```bash
clichefix check docs/ --fail-above 60                    # exit code 1 if a file scores above 60
clichefix check README.md --diff-base origin/main        # count only the lines this pull request changed
git log -1 --format=%B | clichefix check --commit-msg    # a commit message
```

In GitHub Actions (there is no release tag yet, so it uses `main`):

```yaml
- uses: actions/checkout@v4
  with: {fetch-depth: 0}
- uses: KazKozDev/clichefix@main
  with: {paths: "docs README.md", fail-above: 60, format: github, diff-base: origin/main, check-pr-body: true}
```

`format: github` marks the flagged lines in the pull request. Add `check-commits: true` in a separate step to check every commit message: inside one step, a failed files check stops the rest. pre-commit hooks `clichefix` (staged `.md`, `.txt`, `.rst` files) and `clichefix-commit-msg` are in `.pre-commit-hooks.yaml`. To use them, add this to your own `.pre-commit-config.yaml` (replace `REV` with a tagged release once there is one):

```yaml
repos:
  - repo: https://github.com/KazKozDev/clichefix
    rev: REV # a tagged release, e.g. v1.2.0
    hooks:
      - id: clichefix
      - id: clichefix-commit-msg
```

## Make the model avoid its own cliches in the next prompt

You asked a model to rewrite the text and you want it to stop reaching for the same words.

```bash
clichefix check draft.txt --anti-prompt
```

```text
Write like a person, not a template.
Do not use these words and phrases: 'in today's fast-paced', 'leverage', 'seamless', 'empowers teams to', 'unlock', 'crucial', 'robust', 'moreover'.
Keep the tone plain; no enthusiasm, apologies or reassurance phrases.
```

Paste that into your next prompt. The list is built from what the check found in your text. Coding agents can call clichefix themselves through an MCP server (`clichefix mcp`), a Claude Code plugin or a Cursor rule: [docs/agents.md](agents.md).

## Let a model fix what clichefix found

`clichefix rewrite` asks an LLM to rewrite the text and then checks the answer itself, with the same engine that gives the score, not with the model. If places are still flagged, it asks again about those places only, up to 3 tries (`--rounds`). A later try is kept only if it loses no numbers or links and the score goes down, so the loop cannot make the text worse. Your file is never changed: the result goes to the screen, or to `--out`, or as a diff with `--diff`.

It works with your Anthropic key or with a local model through `--base-url` (any server that speaks the OpenAI chat format). Use a model that answers directly: a local reasoning model thinks first, is slow and may return no text, and very small models sometimes cut the text or copy the instructions into it. Tried with `qwen3:4b-instruct-2507-q4_K_M` (2.5 GB, a few seconds) on a short draft. If the result still has lost numbers or links or a big length change, the command says so and exits with 1. The check cannot tell whether the meaning changed, only whether numbers and links survived: read the result.

## All commands

By purpose (click to open):

### Check

```bash
clichefix check docs/                           # every file in a folder, worst first
clichefix check draft.txt --mode docs           # kind of text: general, academic, business, fiction, social, docs, or auto to guess
clichefix check draft.txt --era gpt5            # which model wrote it: gpt4, gpt4o, gpt5, gpt6 (words typical of older models count less)
clichefix check draft.txt --json --fail-above 60    # print JSON; exit code 1 if the hand score is above 60
clichefix check draft.txt --score logistic      # also print the frozen batch-1 logistic score (off by default; the 0-100 score stays)
clichefix check draft.txt --categories lexical,phrasal --min-weight 2   # count only these kinds of markers and only the strong ones
clichefix check draft.txt --grammar             # also look at grammar (needs: pip install 'clichefix[nlp]')
clichefix check draft.txt --predictability     # extra number from two local language models (Binoculars; slow, about 10 GB of memory); low = predictable, model-like; not part of the score
clichefix check draft.txt --classifier          # extra estimate from a ready-made classifier; needs clichefix[classifier] and a model on disk; not part of the score
```


### Fix

```bash
clichefix check draft.txt --diff                # show the safe fixes without changing the file
clichefix check draft.txt --fix                 # apply them: invisible characters, no-break spaces, utm_* in links
clichefix check draft.md --fix-words --diff     # swap stock words for plain ones (leverage -> use) and show the diff
clichefix check draft.txt --anti-prompt         # print a "do not use these words" list for your next prompt
```


### Compare and report

```bash
clichefix diff old.txt new.txt                  # what was removed, what appeared, how the score changed
clichefix diff old.txt new.txt --format github  # mark findings whose count went up; a move, or the same finding removed in one place and added in another, is not annotated
clichefix check draft.txt --html report.html    # save the text with every flagged place highlighted
```


### Code comments and commit messages

```bash
clichefix check src --comments                  # check only the comments and docstrings in source code
git log -1 --format=%B | clichefix check --commit-msg    # lines starting with # and trailers like Co-Authored-By are ignored
```


### Pull requests and old text

```bash
clichefix check docs/ --format github           # mark the flagged lines in a GitHub Actions run (or --format sarif)
clichefix check README.md --diff-base origin/main   # count only the lines changed in this pull request
clichefix check docs --update-baseline          # old text full of findings: save the current ones once ...
clichefix check docs --baseline --fail-above 60 # ... then only new findings count
```


### Pages, agents and other tools

```bash
clichefix export-web clichefix.html             # write one HTML page that checks text in the browser
clichefix init                                  # create .clichefix.toml and add instructions for coding agents to AGENTS.md
clichefix mcp                                   # start an MCP server so coding agents can call clichefix (docs/mcp.md)
clichefix export-vale styles                    # export the dictionary as a Vale style (docs/vale.md)
ANTHROPIC_API_KEY=... clichefix rewrite draft.md --diff      # optional: an LLM rewrites it, clichefix checks the result and asks again (up to 3 tries); this sends the text to the API
clichefix rewrite draft.md --base-url http://localhost:11434/v1 --model qwen3:4b-instruct-2507-q4_K_M   # the same with a local model (Ollama, LM Studio, llama.cpp): nothing leaves your machine
```


### From Python

```python
from clichefix import analyze

print(analyze("Let's delve into the rich tapestry of...").score)
```


## How it works

clichefix hides code, block quotes and URLs, then matches 307 dictionary markers against the text: words with their inflections, phrases and patterns. Each marker has a weight and an evidence grade from A (measured) to D (from memory). Whole-text detectors add what no single word shows: sentence rhythm, structure (including staccato and a rhetorical colon), repetition, vocabulary spread, concreteness, technical traces, syntax, a corrective pivot, and counter-signals that count in favour of a human text. Weights add up per category, with a penalty for repeats, and become the 0-100 hand score. `--score logistic` prints a second number from the frozen batch-1 weights. The formula is in [docs/scoring.md](scoring.md). The batch is in [docs/corpus-checks.md](corpus-checks.md).

```text
text → hide code and quotes → match markers + run detectors → weights per category → score 0–100 + report
```

## Configuration

Put `.clichefix.toml` in your project (`clichefix init` creates one) or a `[tool.clichefix]` table in `pyproject.toml`.

| Option | Default | What it does |
|---|---|---|
| `mode` | `general` | kind of text: `general`, `academic`, `business`, `fiction`, `social`, `docs`, or `auto` to guess |
| `era` | none | which model wrote the text (`gpt4`, `gpt4o`, `gpt5`, `gpt6`) or a date like `2025-03`; markers of other eras count less |
| `fail_above` | none | exit code 1 above this score |
| `skip_quotes` | `block` | `none`, `block` (lines starting with `>`) or `all` (also quoted passages) |
| `detectors` | `true` | whole-text detectors on or off |
| `disable` | `[]` | marker ids, categories or signal ids to switch off |
| `allow` | `[]` | words and phrases that are never flagged |
| `dictionary` | none | folder with your own marker YAML files |
| `grammar` | `false` | grammar signals; needs `clichefix[nlp]` |
| `classifier` | `false` | extra estimate from a ready-made classifier, not part of the score; needs `clichefix[classifier]` and a model on disk |
| `predictability` | `false` | Binoculars number, not part of the score; `true` or a pair of model names/folders; needs `clichefix[classifier]` and two models on disk |
| `score` | `hand` | `hand` is the 0-100 score. `logistic` also prints the frozen batch-1 score. Cuts stay 29 for fiction, 44 for academic and 40 otherwise. `--fail-above` still uses the hand score. The command line prints the logistic score only with this setting. The web page always shows it next to the hand score. With `logistic` or `predictability`, the report also prints a plain-language verdict, including about what share of texts in that pattern were the wrong kind. On the public RAID slice the logistic score was near chance (AUC 0.52), so those shares hold only for text like ours. It is not proof of who wrote the text. |

```toml
mode = "docs"                          # kind of text: general, academic, business, fiction, social, docs, or "auto" to guess
era = "gpt5"                           # which model wrote the texts (gpt4, gpt4o, gpt5, gpt6), or a date like 2025-03
fail_above = 40                        # exit code 1 when the hand score is above this
score = "hand"                         # or "logistic" to also print the frozen batch-1 score
skip_quotes = "block"                  # "none", "block" (lines starting with >) or "all" (also quoted passages)
disable = ["lex-moreover", "format"]   # marker ids or categories to switch off
allow = ["robust", "game plan"]        # words that are never flagged
```

Skip text with `<!-- clichefix: off -->` ... `<!-- clichefix: on -->`, or `clichefix: ignore` on one line (`clichefix: ignore-next` for the next one). Code and block quotes are skipped by default.

### Environment variables

| Variable | Required | What it does |
|---|---|---|
| `ANTHROPIC_API_KEY` | only for `clichefix rewrite` without `--base-url` | the optional LLM rewrite sends the text to the Anthropic API with your key |
| `CLICHEFIX_REWRITE_MODEL` | no | model for `clichefix rewrite` (default `claude-sonnet-5-5`; required with a local server) |
| `CLICHEFIX_REWRITE_URL` | no | a local or OpenAI-compatible server for `clichefix rewrite` instead of Anthropic, for example `http://localhost:11434/v1` |

## Requirements

- Python 3.11 or newer
- macOS or Linux (CI runs on Linux with Python 3.11 and 3.12; the author runs it on macOS)
- English text
- optional extras: `clichefix[rich]` (colours), `clichefix[nlp]` (spaCy grammar), `clichefix[classifier]`

## Limitations

- It is an editing aid, not an AI detector. The score shows how templated a text sounds, not who wrote it.
- English only. Fiction is the weakest kind of text; some LLMs are caught far better than others.
- There is no clean accuracy test yet: the held-back part was seen while the tool was built (see above).
- Most markers have little data behind them, so their weights come from published word lists.
- Windows, the `.bat` launcher and the Cursor rule are untested.
- It is not on PyPI yet.

## Manual installation

```bash
git clone https://github.com/KazKozDev/clichefix
cd clichefix
pip install -e ".[dev]"
```

For colours: `pip install 'clichefix[rich] @ git+https://github.com/KazKozDev/clichefix'`.

## Web page without a terminal

Download the repository and double-click:

- macOS: `start-clichefix.command` (the first time: right-click, Open)
- Windows: `start-clichefix.bat` (not tested yet)
- Linux: run `./start-clichefix.sh`

It opens the page in your browser and uploads nothing ([docs/web.md](web.md)). Without Python or internet it opens the ready-made `clichefix.html` from the same folder.

### Second opinion in the web page

The page's settings hold a **Second opinion (Binoculars)** switch, off by default. It needs the page started by `start-clichefix.sh`, which also starts a small local helper on 127.0.0.1 (random port, random token; it stops when the script exits). The panel downloads the same two models `--predictability` uses (about 10 GB, once, into the normal Hugging Face cache, with a progress bar) and then shows the Binoculars number next to the score with its plain-words meaning. The score never changes. Opened as a plain file without the helper, the switch stays off and the panel says how to start it.

## Development

```bash
pytest && ruff check . && mypy src
```
