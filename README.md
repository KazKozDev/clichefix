# clichefix

Clean up drafts you wrote with an LLM. clichefix marks the stock phrases, formatting habits and
structural patterns that make a text sound machine-written, says why each one stands out, and suggests
a plainer wording. It can apply the safe fixes and write an instruction telling the model what to avoid next time.

> **This is an editing aid, not an AI detector, and the score does not prove who wrote a text.**
> A single marker proves nothing: people write "delve" and use em dashes too. The score says how much
> a text *sounds like* typical generation. Use it on your own drafts, not to accuse anyone.

## What it does

```text
$ clichefix check draft.txt
In today's fast-paced (phrasal): Empty opener that says nothing.  ->  (delete) start with the actual topic
crucial (lexical): Adjective from the LLM vocabulary: inflated or empty evaluation.  ->  important, needed
leverage (lexical): Verb from the LLM vocabulary: used far more than in human writing.  ->  use
...
Score: 71/100 (strong), 22 words, 10 hits
```

(Output shortened; the real one also has a table by category.) The score runs from 0 (clean) to 100; texts under 150 words are less reliable.

## Install

```bash
pip install git+https://github.com/KazKozDev/clichefix     # until it is on PyPI
```

Add `[rich]` for coloured output. Working on clichefix itself: `pip install -e ".[dev]"` from a clone.

## No terminal? One click

Download or copy the whole folder, then double-click:

- **macOS:** `start-clichefix.command` (the first time: right-click, Open)
- **Windows:** `start-clichefix.bat`
- **Linux:** `./start-clichefix.sh`

It opens a web page in your browser with almost everything the command line does ([docs/web.md](docs/web.md)). Nothing is uploaded.
It needs Python 3.11+ and installs PyYAML into its own folder `~/.clichefix-app`, not into your system Python. Without Python or internet it opens the ready-made `clichefix.html` from the same folder. (The `.bat` file has not been tried on Windows yet.)

## Use

Start here:

```bash
clichefix check draft.txt
```

You get the score and every flagged place with a reason and a plainer wording. More commands, by group (click to open):

<details>
<summary><b>Check</b></summary>

```bash
clichefix check draft.txt                       # one file
clichefix check docs/                           # a folder, worst file first
clichefix check draft.txt --mode docs           # text type: general, business, fiction, social, docs, or auto to guess
clichefix check draft.txt --era gpt5            # text from a recent model: older-style words count less
clichefix check draft.txt --json --fail-above 60    # JSON output; exit code 1 when the score is above 60
clichefix check draft.txt --categories lexical,phrasal --min-weight 2   # only these kinds, only strong hits
clichefix check draft.txt --grammar             # grammar signals (needs: pip install 'clichefix[nlp]')
```

</details>

<details>
<summary><b>Fix</b></summary>

```bash
clichefix check draft.txt --diff                # show the safe fixes, write nothing
clichefix check draft.txt --fix                 # apply them (invisible characters, no-break spaces, utm_* in URLs)
clichefix check draft.md --fix-words --diff     # swap stock words for plain ones (leverage -> use), show the diff
clichefix check draft.txt --anti-prompt         # print an instruction for the LLM that bans the clichés found
```

</details>

<details>
<summary><b>Compare and report</b></summary>

```bash
clichefix diff old.txt new.txt                  # which clichés left, which appeared, how the score moved
clichefix check draft.txt --html report.html    # the text with every flagged place highlighted
```

</details>

<details>
<summary><b>Other kinds of text</b></summary>

```bash
clichefix check src --comments                  # only comments and docstrings of source files
git log -1 --format=%B | clichefix check --commit-msg    # a commit message (comments and trailers are ignored)
```

</details>

<details>
<summary><b>Pull requests and old text</b></summary>

```bash
clichefix check docs/ --format github           # annotations in a GitHub Actions run (or --format sarif)
clichefix check README.md --diff-base origin/main   # count only the lines changed in this pull request
clichefix check docs --update-baseline          # old text with many findings: record them once ...
clichefix check docs --baseline --fail-above 60 # ... then only new findings count
```

</details>

<details>
<summary><b>Pages, agents and other tools</b></summary>

```bash
clichefix export-web clichefix.html             # one HTML page that checks text in the browser (see docs/web.md)
clichefix init                                  # starter .clichefix.toml and a block for coding agents in AGENTS.md
clichefix mcp                                   # MCP server for coding agents (see docs/mcp.md)
clichefix export-vale styles                    # the dictionary as a Vale style (see docs/vale.md)
ANTHROPIC_API_KEY=... clichefix rewrite draft.md > better.md   # optional LLM rewrite; sends the text to the API
```

</details>

<details>
<summary><b>From Python</b></summary>

```python
from clichefix import analyze

report = analyze("Let's delve into the rich tapestry of...")
print(report.score)
```

</details>

## Settings

Put `.clichefix.toml` in your project (`clichefix init` creates a starter), or a `[tool.clichefix]` table in `pyproject.toml`:

```toml
mode = "docs"                          # general, business, fiction, social, docs, or "auto"
era = "gpt5"                           # model era of your texts (or a date, 2025-03): older-style words count less
fail_above = 40                        # exit code 1 above this score
skip_quotes = "block"                  # none | block | all
disable = ["lex-moreover", "format"]   # marker ids or categories to switch off
allow = ["robust", "game plan"]        # words that are never flagged
```

Skip part of a text:

| what | how |
|---|---|
| a stretch | `<!-- clichefix: off -->` ... `<!-- clichefix: on -->` |
| one line | `clichefix: ignore` on that line |
| the next line | `clichefix: ignore-next` |

Code and block quotes are skipped by default.

## CI and pre-commit

GitHub Action, in `.github/workflows/prose.yml`:

```yaml
- uses: actions/checkout@v4
  with: {fetch-depth: 0}                # needed for diff-base and check-commits
- uses: KazKozDev/clichefix@main        # no release tag yet; pin a tag once there is one
  with:
    paths: "docs README.md"
    fail-above: 60
    format: github                      # annotations on the changed lines
    diff-base: origin/main              # count only lines changed in the pull request
    check-pr-body: true                 # also the pull request description
```

`check-commits: true` checks every commit message of the pull request. If it should run next to the files check, give it its own step: a step stops the job when it fails.

pre-commit has two hooks: `clichefix` (staged `.md`, `.txt`, `.rst` files) and `clichefix-commit-msg` (the commit message). Both hooks and the Action were run from this repository on 11 December 2026.

## Coding agents

A Claude Code plugin (skill and MCP server), a Cursor rule (`clichefix init --cursor`), an MCP server and an `AGENTS.md` block: [docs/agents.md](docs/agents.md).

## How well does it work

We measured it on our own texts: 160 written by people before ChatGPT (30 of them by non-native learners) and 190 from five models. The table is for the part used to tune the tool (119 human, 133 model texts); 95% intervals in brackets.

| score at or above | human texts flagged | model texts flagged |
|---|---|---|
| 15 | 47% [38–56%] | 85% [78–91%] |
| 40 | 6% [2–11%] | 50% [42–59%] |
| 70 | 1% [0–3%] | 16% [10–23%] |

How to read it:

- **A low score proves nothing.** Nearly half of human texts reach 15. A score of 40 or more is rare in human texts (6%), so it is worth a look, not an accusation.
- **Some models are caught much better than others.** 66% of DeepSeek and Gemini texts reach 40, 29–38% of Claude, GPT and Grok texts. Texts written with "avoid clichés" in the prompt still reach 40 half the time.
- **Text type matters.** Strongest on academic and social writing, weakest on fiction.
- **Separation (AUC) is 0.82 on the tuning part and 0.75 on a held-back part.** The held-back part was seen while the tool was built, so 0.75 is an estimate; a clean test with new texts has not been done.
- **Non-native writers were not flagged more often** (4% against 7% at 40), but this rests on 23 essays. We have no model texts that a person then edited.
- **Most markers have no data behind them.** Of 292, 218 never occur in our corpus and 60 occur fewer than five times; their weights come from published word lists.

Details and limits: [docs/corpus-checks.md](docs/corpus-checks.md).

## Compared with similar tools

| tool | form | score | fixes text | AUC on our corpus |
|---|---|---|---|---|
| **clichefix** | CLI, library, web page | 0-100, places and reasons | safe fixes, anti-prompt | 0.80 (tuned on part of it) |
| slop-guard | CLI, MCP | 0-100, 100 = clean | no | 0.43 |
| defluff | CLI, MCP | 0-1 | no | 0.41 |
| slopvac | CLI, needs Vale | 0-100 | via agents | 0.34 |
| slop-chop | CLI, Action, web | density | yes | 0.50 |
| dslop, vale-ai-tells, vale-llm-slop | CLI, Vale styles | flags and alerts | no | not run |
| unsloppify, unslop, slopbuster, deslop-text | skills and plugins | varies | rewrite with an LLM | not run |

A low AUC is not a verdict on the others: they answer a different question (is there filler in this text, whoever wrote it). On the held-back part clichefix scores 0.75 against 0.55, 0.46, 0.35 and 0.45 (table order). Licences and where clichefix is behind: [docs/comparison.md](docs/comparison.md).

## Status and docs

Early version (0.1.0): a 292-marker dictionary, eight whole-text detectors ([docs/detectors.md](docs/detectors.md)), text modes, HTML report, safe fixes, folder check and `diff`. Optional: `--classifier` shows a ready-made AI-text classifier's estimate next to the score (needs `clichefix[classifier]` and a model on disk; it is not part of the score).

More: [output format](docs/json-output.md), [architecture](docs/architecture.md), [marker format](docs/marker-schema.md), [evidence behind the dictionary](docs/evidence-base.md).

## License

MIT, see [LICENSE](LICENSE). The evaluation texts in `eval/corpus/` are not part of the repository and keep their own licences.
