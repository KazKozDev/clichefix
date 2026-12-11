# clichefix — Python linter for LLM-written English text

Find LLM-sounding phrases in your text and get plainer wording.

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

You used an LLM and the text sounds templated: the same stock phrases keep coming back. Readers notice them and trust the text less.

```bash
clichefix check draft.txt                    # every flagged place, with a reason and a plainer wording
clichefix check draft.txt --diff             # show the safe fixes, change nothing
clichefix check draft.txt --fix              # apply them: invisible characters, no-break spaces, utm_* in links
clichefix check draft.md --fix-words --diff  # swap stock words for plain ones (leverage -> use)
```

You edit the rest by hand. To work in a browser instead, `clichefix export-web clichefix.html` writes one offline page that does the same.

## Stop LLM clichés from reaching your docs and pull requests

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

`format: github` marks the flagged lines in the pull request. Add `check-commits: true` in a separate step to check every commit message. pre-commit hooks `clichefix` and `clichefix-commit-msg` are in `.pre-commit-hooks.yaml`.

## Make the model avoid its own clichés in the next prompt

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

## How it works

clichefix hides code, block quotes and URLs, then matches 292 dictionary markers against the text: words with their inflections, phrases and patterns. Each marker has a weight and an evidence grade from A (measured) to D (from memory). Eight whole-text detectors add what no single word shows: sentence rhythm, structure, repetition, vocabulary spread, concreteness, technical traces, syntax, and counter-signals that count in favour of a human text. Weights add up per category, with a penalty for repeats, and become the score. The formula is in [docs/scoring.md](docs/scoring.md).

```text
text → hide code and quotes → match markers + run detectors → weights per category → score 0–100 + report
```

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

Skip text with `<!-- clichefix: off -->` … `<!-- clichefix: on -->`, or put `clichefix: ignore` on one line (`clichefix: ignore-next` for the next one).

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
- English only. Fiction is the weakest kind of text; some LLMs are caught far better than others (DeepSeek and Gemini more than Claude, GPT and Grok).
- On our own corpus the AUC is 0.82 on the part used for tuning and 0.75 on a held-back part that we had seen. There is no clean test yet.
- 218 of the 292 markers never occur in our corpus, so their weights come from published word lists.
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

### Web page without a terminal

Download the repository and double-click `start-clichefix.command` (macOS, the first time: right-click, Open) or run `./start-clichefix.sh` (Linux). It opens the page in your browser and uploads nothing ([docs/web.md](docs/web.md)). Without Python or internet it opens the ready-made `clichefix.html`.

### Development

```bash
pytest && ruff check . && mypy src
```

</details>

---

<div align="center">

![macOS](https://img.shields.io/badge/macOS-333?style=flat-square&logo=apple&logoColor=fff) ![Linux](https://img.shields.io/badge/Linux-333?style=flat-square&logo=linux&logoColor=fff)

[![Tests](https://github.com/KazKozDev/clichefix/actions/workflows/ci.yml/badge.svg)](https://github.com/KazKozDev/clichefix/actions/workflows/ci.yml) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue?style=flat-square) [![License: MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)

[Issues](https://github.com/KazKozDev/clichefix/issues) · [License](LICENSE) · [Architecture](docs/architecture.md) · [Accuracy](docs/corpus-checks.md) · [Comparison](docs/comparison.md) · [Detectors](docs/detectors.md) · [Agents](docs/agents.md)
<!-- TODO(user): add your LinkedIn link at the end of this row -->

</div>
