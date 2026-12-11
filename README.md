# clichefix — Python library for finding LLM cliches in English text

clichefix is a Python library that finds the stock phrases that make LLM-written text sound templated.

Such text is easy to spot: the same stock phrases keep coming back. Readers notice them and trust the text less, as if the author did not put in the effort. Reading a draft for these by eye is slow, and after a while you stop seeing them yourself.

clichefix does that read-through for you. It shows where the text sounds like an LLM and suggests plainer wording. Then you edit the text yourself, or ask the model to rewrite it using a "do not use these words" list that clichefix makes. It can also apply the safe fixes for you.

> **An editing aid, not an AI detector.** The score shows how templated a text sounds, not who wrote it.

```bash
pip install git+https://github.com/KazKozDev/clichefix
```

![The clichefix web page: a draft is pasted, stock phrases are highlighted with a score, a menu swaps stock words and the score drops](https://raw.githubusercontent.com/KazKozDev/clichefix/main/docs/img/demo.gif)

Offline by default · 292 markers with reasons · Open source

---

## Quick start

```bash
pip install git+https://github.com/KazKozDev/clichefix
```

This adds the `clichefix` command. It is not on PyPI yet.

```bash
clichefix check draft.txt
```

It prints every flagged place with the reason and a plainer wording, then a score from 0 (clean) to 100. Texts under 150 words get a warning: the score is less reliable.

## Clean up a draft you wrote with ChatGPT or Claude

You used an LLM and the text sounds templated. Check it, look at the safe fixes, apply them, then edit the rest by hand.

```bash
clichefix check draft.txt                    # every flagged place, with a reason and a plainer wording
clichefix check draft.txt --diff             # show the safe fixes, change nothing
clichefix check draft.txt --fix              # apply them: invisible characters, no-break spaces, utm_* in links
clichefix check draft.md --fix-words --diff  # swap stock words for plain ones (leverage -> use)
```

To work in a browser instead, `clichefix export-web clichefix.html` writes one offline page that does the same. Without a terminal, see "Web page without a terminal" at the bottom.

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

`format: github` marks the flagged lines in the pull request. Add `check-commits: true` in a separate step to check every commit message: inside one step, a failed files check stops the rest. pre-commit hooks `clichefix` (staged `.md`, `.txt`, `.rst` files) and `clichefix-commit-msg` are in `.pre-commit-hooks.yaml`.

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

Paste that into your next prompt. The list is built from what the check found in your text. Coding agents can call clichefix themselves through an MCP server (`clichefix mcp`), a Claude Code plugin or a Cursor rule: [docs/agents.md](docs/agents.md).

## All commands

By purpose (click to open):

<details>
<summary><b>Check</b></summary>

```bash
clichefix check docs/                           # every file in a folder, worst first
clichefix check draft.txt --mode docs           # kind of text: general, business, fiction, social, docs, or auto to guess
clichefix check draft.txt --era gpt5            # which model wrote it: gpt4, gpt4o, gpt5, gpt6 (words typical of older models count less)
clichefix check draft.txt --json --fail-above 60    # print JSON; exit code 1 if the score is above 60
clichefix check draft.txt --categories lexical,phrasal --min-weight 2   # count only these kinds of markers and only the strong ones
clichefix check draft.txt --grammar             # also look at grammar (needs: pip install 'clichefix[nlp]')
clichefix check draft.txt --classifier          # extra estimate from a ready-made classifier; needs clichefix[classifier] and a model on disk; not part of the score
```

</details>

<details>
<summary><b>Fix</b></summary>

```bash
clichefix check draft.txt --diff                # show the safe fixes without changing the file
clichefix check draft.txt --fix                 # apply them: invisible characters, no-break spaces, utm_* in links
clichefix check draft.md --fix-words --diff     # swap stock words for plain ones (leverage -> use) and show the diff
clichefix check draft.txt --anti-prompt         # print a "do not use these words" list for your next prompt
```

</details>

<details>
<summary><b>Compare and report</b></summary>

```bash
clichefix diff old.txt new.txt                  # what was removed, what appeared, how the score changed
clichefix check draft.txt --html report.html    # save the text with every flagged place highlighted
```

</details>

<details>
<summary><b>Code comments and commit messages</b></summary>

```bash
clichefix check src --comments                  # check only the comments and docstrings in source code
git log -1 --format=%B | clichefix check --commit-msg    # lines starting with # and trailers like Co-Authored-By are ignored
```

</details>

<details>
<summary><b>Pull requests and old text</b></summary>

```bash
clichefix check docs/ --format github           # mark the flagged lines in a GitHub Actions run (or --format sarif)
clichefix check README.md --diff-base origin/main   # count only the lines changed in this pull request
clichefix check docs --update-baseline          # old text full of findings: save the current ones once ...
clichefix check docs --baseline --fail-above 60 # ... then only new findings count
```

</details>

<details>
<summary><b>Pages, agents and other tools</b></summary>

```bash
clichefix export-web clichefix.html             # write one HTML page that checks text in the browser
clichefix init                                  # create .clichefix.toml and add instructions for coding agents to AGENTS.md
clichefix mcp                                   # start an MCP server so coding agents can call clichefix (docs/mcp.md)
clichefix export-vale styles                    # export the dictionary as a Vale style (docs/vale.md)
ANTHROPIC_API_KEY=... clichefix rewrite draft.md > better.md   # optional: an LLM rewrites the text; this sends it to the API
```

</details>

<details>
<summary><b>From Python</b></summary>

```python
from clichefix import analyze

print(analyze("Let's delve into the rich tapestry of...").score)
```

</details>

## How it works

clichefix hides code, block quotes and URLs, then matches 292 dictionary markers against the text: words with their inflections, phrases and patterns. Each marker has a weight and an evidence grade from A (measured) to D (from memory). Eight whole-text detectors add what no single word shows: sentence rhythm, structure, repetition, vocabulary spread, concreteness, technical traces, syntax, and counter-signals that count in favour of a human text. Weights add up per category, with a penalty for repeats, and become the score. The formula is in [docs/scoring.md](docs/scoring.md).

```text
text → hide code and quotes → match markers + run detectors → weights per category → score 0–100 + report
```

## Does the score mean anything?

We tested it on our own texts: 160 written by people before ChatGPT and 190 written by five LLMs. The numbers below come from the part we used to tune the tool (119 human texts, 133 LLM texts).

![Share of human and model texts flagged at score 15, 40 and 70, with 95% intervals](docs/img/scores.jpg)

- **A low score proves nothing.** Nearly half of human texts score 15 or more.
- **A high score is worth a look, not an accusation.** Only 6% of human texts score 40 or more.
- **Some LLMs are caught far better than others.** 66% of DeepSeek and Gemini texts score 40 or more, but only 29–38% of Claude, GPT and Grok texts.
- **The test is not clean.** The tool tells human and LLM texts apart with an AUC of 0.82 (0.5 is a coin flip, 1 is perfect). On a held-back part it was 0.75, but we had seen that part while building the tool, so treat it as an estimate.
- **Fiction is the hardest type of text** for the tool.
- **Most markers have little data behind them.** Of 292, 278 occur fewer than five times in our texts, so their weights come from published word lists.
- **Non-native writers** were not flagged more often (4% against 7% at score 40), but that rests on 23 essays.

Details: [docs/corpus-checks.md](docs/corpus-checks.md).

## How it compares

We ran four similar tools on the same texts. The number is the AUC, as above.

![Comparison with similar tools: form, score, fixes and AUC on our corpus](docs/img/comparison.jpg)

A low number does not mean the others are bad: they answer a different question (is there filler in the text, whoever wrote it). clichefix was tuned on part of these texts, which is why its number has a star. Details: [docs/comparison.md](docs/comparison.md).

## Configuration

Put `.clichefix.toml` in your project (`clichefix init` creates one) or a `[tool.clichefix]` table in `pyproject.toml`.

| Option | Default | What it does |
|---|---|---|
| `mode` | `general` | kind of text: `general`, `business`, `fiction`, `social`, `docs`, or `auto` to guess |
| `era` | none | which model wrote the text (`gpt4`, `gpt4o`, `gpt5`, `gpt6`) or a date like `2025-03`; markers of other eras count less |
| `fail_above` | none | exit code 1 above this score |
| `skip_quotes` | `block` | `none`, `block` (lines starting with `>`) or `all` (also quoted passages) |
| `detectors` | `true` | whole-text detectors on or off |
| `disable` | `[]` | marker ids, categories or signal ids to switch off |
| `allow` | `[]` | words and phrases that are never flagged |
| `dictionary` | none | folder with your own marker YAML files |
| `grammar` | `false` | grammar signals; needs `clichefix[nlp]` |
| `classifier` | `false` | extra estimate from a ready-made classifier, not part of the score; needs `clichefix[classifier]` and a model on disk |

```toml
mode = "docs"                          # kind of text: general, business, fiction, social, docs, or "auto" to guess
era = "gpt5"                           # which model wrote the texts (gpt4, gpt4o, gpt5, gpt6), or a date like 2025-03
fail_above = 40                        # exit code 1 above this score
skip_quotes = "block"                  # "none", "block" (lines starting with >) or "all" (also quoted passages)
disable = ["lex-moreover", "format"]   # marker ids or categories to switch off
allow = ["robust", "game plan"]        # words that are never flagged
```

Skip text with `<!-- clichefix: off -->` ... `<!-- clichefix: on -->`, or `clichefix: ignore` on one line (`clichefix: ignore-next` for the next one). Code and block quotes are skipped by default.

### Environment variables

| Variable | Required | What it does |
|---|---|---|
| `ANTHROPIC_API_KEY` | only for `clichefix rewrite` | the optional LLM rewrite sends the text to the Anthropic API with your key |
| `CLICHEFIX_REWRITE_MODEL` | no | model for `clichefix rewrite` (default `claude-sonnet-5-5`) |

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

<details>
<summary>Manual installation, web page without a terminal, development setup</summary>

### From source

```bash
git clone https://github.com/KazKozDev/clichefix
cd clichefix
pip install -e ".[dev]"
```

For colours: `pip install 'clichefix[rich] @ git+https://github.com/KazKozDev/clichefix'`.

### Web page without a terminal

Download the repository and double-click:

- macOS: `start-clichefix.command` (the first time: right-click, Open)
- Windows: `start-clichefix.bat` (not tested yet)
- Linux: run `./start-clichefix.sh`

It opens the page in your browser and uploads nothing ([docs/web.md](docs/web.md)). Without Python or internet it opens the ready-made `clichefix.html` from the same folder.

### Development

```bash
pytest && ruff check . && mypy src
```

</details>

---

<div align="center">

![macOS](https://img.shields.io/badge/macOS-333?style=flat-square&logo=apple&logoColor=fff) ![Linux](https://img.shields.io/badge/Linux-333?style=flat-square&logo=linux&logoColor=fff)

[![Tests](https://github.com/KazKozDev/clichefix/actions/workflows/ci.yml/badge.svg)](https://github.com/KazKozDev/clichefix/actions/workflows/ci.yml) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue?style=flat-square) [![License: MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)

[Issues](https://github.com/KazKozDev/clichefix/issues) · [License](LICENSE) · [Architecture](docs/architecture.md) · [Detectors](docs/detectors.md) · [Output format](docs/json-output.md) · [Marker format](docs/marker-schema.md) · [Evidence](docs/evidence-base.md) · [Agents](docs/agents.md) · [LinkedIn](https://www.linkedin.com/in/kazkozdev)

</div>
