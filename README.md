# clichefix

Clean up drafts you wrote with an LLM. clichefix marks the stock phrases, formatting habits and
structural patterns that make a text sound machine-written, says why each one stands out, and suggests
a plainer rewrite. It can also apply the safe fixes for you and write an instruction that tells the
model what to avoid next time.

> **This is an editing aid, not an AI detector, and the score does not prove who wrote a text.**
> A single marker proves nothing: people write "delve" and use em dashes too. The score says how much
> a text *sounds like* typical generation. Use it on your own drafts, not to accuse anyone.

## Install

```bash
pip install git+https://github.com/KazKozDev/clichefix     # until it is on PyPI
pip install 'clichefix[rich] @ git+https://github.com/KazKozDev/clichefix'   # same, with coloured output
```

Working on clichefix itself: `pip install -e ".[dev]"` from a clone.

## No terminal? One click

Download or copy the whole folder, then double-click:

- **macOS:** `start-clichefix.command` (the first time: right-click, Open)
- **Windows:** `start-clichefix.bat`
- **Linux:** `./start-clichefix.sh`

It opens the clichefix web page in your browser: paste a text, see the marked places and the score, fix, compare two versions, copy an instruction for an LLM, save a report. It does almost everything the command line does, except what needs models, an API key or git ([docs/web.md](docs/web.md)). Nothing is uploaded.
It needs Python 3.11+ and installs the one dependency (PyYAML) into its own folder `~/.clichefix-app`, not into your
system Python. With no Python or no internet it opens the ready-made `clichefix.html` from the same folder, which needs
nothing. (The `.bat` file has not been tried on Windows yet.)

## Use

Start here:

```bash
clichefix check draft.txt
```

You get a score from 0 to 100, the flagged places, and a reason and a plainer wording for each. Everything below is an option or another command.

### Check

```bash
clichefix check draft.txt                       # one file
clichefix check docs/                           # a folder, worst file first
clichefix check draft.txt --mode docs           # text type: general, business, fiction, social, docs, or auto to guess
clichefix check draft.txt --era gpt5            # text from a recent model: older-style words count less
clichefix check draft.txt --json --fail-above 60    # JSON output; exit code 1 when the score is above 60
clichefix check draft.txt --categories lexical,phrasal --min-weight 2   # only these kinds, only strong hits
clichefix check draft.txt --grammar             # grammar signals (needs: pip install 'clichefix[nlp]')
```

### Fix

```bash
clichefix check draft.txt --diff                # show the safe fixes, write nothing
clichefix check draft.txt --fix                 # apply them (invisible characters, no-break spaces, utm_* in URLs)
clichefix check draft.md --fix-words --diff     # swap stock words for plain ones (leverage -> use), show the diff
clichefix check draft.txt --anti-prompt         # print an instruction for the LLM that bans the clichés found
```

### Compare and report

```bash
clichefix diff old.txt new.txt                  # which clichés left, which appeared, how the score moved
clichefix check draft.txt --html report.html    # the text with every flagged place highlighted
```

### Other kinds of text

```bash
clichefix check src --comments                  # only comments and docstrings of source files
git log -1 --format=%B | clichefix check --commit-msg    # a commit message (comments and trailers are ignored)
```

### Pull requests and old text

```bash
clichefix check docs/ --format github           # annotations in a GitHub Actions run (or --format sarif)
clichefix check README.md --diff-base origin/main   # count only the lines changed in this pull request
clichefix check docs --update-baseline          # old text with many findings: record them once ...
clichefix check docs --baseline --fail-above 60 # ... then only new findings count
```

### Pages, agents and other tools

```bash
clichefix export-web clichefix.html             # one HTML page that checks text in the browser (see docs/web.md)
clichefix init                                  # starter .clichefix.toml and a block for coding agents in AGENTS.md
clichefix mcp                                   # MCP server for coding agents (see docs/mcp.md)
clichefix export-vale styles                    # the dictionary as a Vale style (see docs/vale.md)
ANTHROPIC_API_KEY=... clichefix rewrite draft.md > better.md   # optional LLM rewrite; sends the text to the API
```

### From Python

```python
from clichefix import analyze

report = analyze("Let's delve into the rich tapestry of...")
print(report.score)
```

## Settings

Put `.clichefix.toml` in your project (or a `[tool.clichefix]` table in `pyproject.toml`):

    mode = "docs"                   # or "auto" to guess from the text
    era = "gpt5"                    # model era of your texts (or a date, 2025-03): older-style words count less
    fail_above = 40
    skip_quotes = "block"            # none | block | all
    disable = ["lex-moreover", "format"]   # marker ids, categories, signal ids
    allow = ["robust", "game plan"]  # never flagged

Skip text with `<!-- clichefix: off -->` ... `<!-- clichefix: on -->`, or one line with `clichefix: ignore`
(`clichefix: ignore-next` skips the next line). Code and block quotes are skipped by default.

## How well does it work

Measured on our own corpus (details and limits: [docs/corpus-checks.md](docs/corpus-checks.md)): 160 human texts written
before ChatGPT, including 30 by non-native learners, and 190 texts from five models. Numbers below are for the part used
to tune the tool (`dev`: 119 human, 133 model texts); 95% intervals in brackets.

| score at or above | human texts flagged | model texts flagged |
|---|---|---|
| 15 | 47% [38–56%] | 85% [78–91%] |
| 40 | 6% [2–11%] | 50% [42–59%] |
| 70 | 1% [0–3%] | 16% [10–23%] |

- Separation (AUC) is 0.82 on `dev`. On a held-back part it was 0.75, but that part was looked at while the tool was
  built, so treat it as an estimate. A clean test needs new texts and has not been done.
- **A low score proves nothing and a "light" label is normal for human writing**: nearly half of human texts reach 15.
  A score of 40 or more is rare in the human texts we have (6%) and worth a look, not an accusation.
- It catches some models far better than others: 66% of DeepSeek and Gemini texts reach 40, 29–38% of Claude, GPT and
  Grok texts. Texts written with "avoid clichés" or "sound human" in the prompt still reach 40 half the time.
- By type of text: strongest on academic and social writing (AUC 0.92 and 0.88), weakest on fiction (0.78; in `fiction`
  mode only 4% of model texts reach 40, and the em dash does not tell the groups apart there). See
  [docs/corpus-checks.md](docs/corpus-checks.md).
- Non-native writers are not flagged more often than native ones here (4% against 7% at 40), but only 23 learner texts
  are in `dev`, all of them essays, and the one flagged is flagged for *moreover/furthermore/in conclusion*, so this is weak evidence. We have no model texts that a person then edited.
- Of 292 markers, 218 never occur in our corpus and 60 more occur fewer than five times: their weights come from
  published word lists, not from our data.

## Compared with similar tools

| tool | form | offline | score | fixes text | run on our corpus (AUC) |
|---|---|---|---|---|---|
| **clichefix** | CLI, library | yes | 0-100, places and reasons | safe fixes only, anti-prompt | 0.80 (tuned on part of it) |
| slop-guard | CLI, MCP | yes | 0-100, 100 = clean | no | 0.43 |
| defluff | CLI, MCP | yes | 0-1 | no | 0.41 |
| slopvac | CLI, needs Vale | yes | 0-100 | via agents | 0.34 |
| dslop | CLI | yes | pattern flags | no | not run |
| slop-chop | CLI, Action, web | yes | density | yes | 0.50 |
| unsloppify, unslop, slopbuster, deslop-text | skills and plugins | partly | varies | rewrite with an LLM | not run |
| vale-ai-tells, vale-llm-slop | Vale styles | yes | alerts | no | not run |

The four we ran answer a different question (is there filler in this text, whoever wrote it), so a low AUC is not a
verdict on them; clichefix was tuned on part of these texts, on the held-back part the numbers are 0.75, 0.55, 0.46, 0.35 and 0.45 (in the order of the table).
Stars, licences, what "not run" means and where clichefix is behind: [docs/comparison.md](docs/comparison.md).

## Status

Early version. Working: a 292-marker dictionary with evidence grades, matching with word forms, whole-text detectors
(rhythm, structure, repetition, vocabulary richness, specificity, technical traces, human counter-signals, optional
spaCy grammar) with thresholds fitted on the corpus ([docs/detectors.md](docs/detectors.md)), text modes, HTML report,
`--fix`, `--anti-prompt`, folder check, `diff`.
Optional: `--classifier` adds a ready-made AI-text classifier's estimate next to the score (extra `clichefix[classifier]`
and a model on disk; not part of the score). Output format: [docs/json-output.md](docs/json-output.md). Perplexity:
measuring tool only (no signal, see docs/detectors.md).

## Coding agents

A Claude Code plugin (skill + MCP server), a Cursor rule (`clichefix init --cursor`), the MCP server and an `AGENTS.md` block: see [docs/agents.md](docs/agents.md).

## CI and pre-commit

    # .github/workflows/prose.yml
    - uses: actions/checkout@v4
    - uses: KazKozDev/clichefix@main    # no release tag yet; pin a tag once one exists
      with: {paths: "docs README.md", fail-above: 60, format: github, diff-base: origin/main, check-pr-body: true}
    # checkout with fetch-depth: 0 so that diff-base can see the base branch

For pre-commit, use the hook in `.pre-commit-hooks.yaml` (checks the staged `.md`, `.txt`, `.rst` files). A second hook, `clichefix-commit-msg` (stage `commit-msg`), checks the commit message; in the Action, `check-commits: true` checks each commit of a pull request (checkout with `fetch-depth: 0`). Both pre-commit hooks were run from this GitHub repository on 11 December 2026 (a bad file and a bad commit message fail, a plain one passes); the Action (files with annotations, PR description, each commit message) was run in a real pull request the same day.

## Layout

See [docs/architecture.md](docs/architecture.md). Marker format: [docs/marker-schema.md](docs/marker-schema.md).
Evidence behind the dictionary: [docs/evidence-base.md](docs/evidence-base.md).

## License

MIT, see [LICENSE](LICENSE). The evaluation texts in `eval/corpus/` are not part of the repository and keep their own licences.
