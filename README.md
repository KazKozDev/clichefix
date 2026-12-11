# clichefix

clichefix is a Python library that finds the stock phrases that make LLM-written text sound templated.

Such text is easy to spot: the same stock phrases keep coming back. Readers notice them and trust the text less, as if the author did not put in the effort. Reading a draft for these by eye is slow, and after a while you stop seeing them yourself.

clichefix does that read-through for you. It shows where the text sounds like an LLM and suggests plainer wording. Then you edit the text yourself, or ask the model to rewrite it using a "do not use these words" list that clichefix makes. It can also apply the safe fixes for you.

> **An editing aid, not an AI detector.** The score shows how templated a text sounds, not who wrote it.

![The clichefix web page: paste a draft, see the highlighted phrases and the score, swap stock words](docs/img/demo.gif)

## Install

```bash
pip install git+https://github.com/KazKozDev/clichefix     # not on PyPI yet
```

Needs Python 3.11 or newer. For coloured output use `pip install 'clichefix[rich] @ git+https://github.com/KazKozDev/clichefix'`. To work on clichefix itself: `pip install -e ".[dev]"` from a clone.

## No terminal?

You can use the web page without a terminal. Download the repository and double-click:

- macOS: `start-clichefix.command` (the first time: right-click, Open)
- Windows: `start-clichefix.bat` (not tested yet)
- Linux: run `./start-clichefix.sh`

It opens the page in your browser and uploads nothing ([docs/web.md](docs/web.md)). Without Python or internet it opens the ready-made `clichefix.html` from the same folder.

## Use

Most of the time you need one command. It prints every flagged place with the reason and a plainer wording, then the score.

```bash
clichefix check draft.txt
```

Other commands, by purpose (click to open):

<details>
<summary><b>Check</b></summary>

```bash
clichefix check docs/                           # a folder, worst file first
clichefix check draft.txt --mode docs           # text type: general, business, fiction, social, docs, auto
clichefix check draft.txt --era gpt5            # text from a recent model: older-style words count less
clichefix check draft.txt --json --fail-above 60    # JSON; exit code 1 above score 60
clichefix check draft.txt --categories lexical,phrasal --min-weight 2   # only these kinds, only strong hits
clichefix check draft.txt --grammar             # grammar signals (pip install 'clichefix[nlp]')
clichefix check draft.txt --classifier          # extra estimate from an AI-text classifier (clichefix[classifier] and a model on disk; not part of the score)
```

</details>

<details>
<summary><b>Fix</b></summary>

```bash
clichefix check draft.txt --diff                # show the safe fixes, write nothing
clichefix check draft.txt --fix                 # apply them (invisible characters, no-break spaces, utm_* in URLs)
clichefix check draft.md --fix-words --diff     # swap stock words for plain ones (leverage -> use)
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
<summary><b>Code comments and commit messages</b></summary>

```bash
clichefix check src --comments                  # only comments and docstrings of source files
git log -1 --format=%B | clichefix check --commit-msg    # comments and trailers are ignored
```

</details>

<details>
<summary><b>Pull requests and old text</b></summary>

```bash
clichefix check docs/ --format github           # annotations in GitHub Actions (or --format sarif)
clichefix check README.md --diff-base origin/main   # only lines changed in this pull request
clichefix check docs --update-baseline          # old text with many findings: record them once ...
clichefix check docs --baseline --fail-above 60 # ... then only new findings count
```

</details>

<details>
<summary><b>Pages, agents and other tools</b></summary>

```bash
clichefix export-web clichefix.html             # one HTML page that checks text in the browser
clichefix init                                  # starter .clichefix.toml and a block for coding agents in AGENTS.md
clichefix mcp                                   # MCP server for coding agents (docs/mcp.md)
clichefix export-vale styles                    # the dictionary as a Vale style (docs/vale.md)
ANTHROPIC_API_KEY=... clichefix rewrite draft.md > better.md   # optional LLM rewrite; sends the text to the API
```

</details>

<details>
<summary><b>From Python</b></summary>

```python
from clichefix import analyze

print(analyze("Let's delve into the rich tapestry of...").score)
```

</details>

## Settings

To set your own defaults, put a `.clichefix.toml` file in your project (`clichefix init` creates one), or a `[tool.clichefix]` table in `pyproject.toml`:

```toml
mode = "docs"                          # general, business, fiction, social, docs, or "auto"
era = "gpt5"                           # model era of your texts, or a date like 2025-03
fail_above = 40                        # exit code 1 above this score
skip_quotes = "block"                  # none | block | all
disable = ["lex-moreover", "format"]   # marker ids or categories to switch off
allow = ["robust", "game plan"]        # words that are never flagged
```

Skip text with `<!-- clichefix: off -->` ... `<!-- clichefix: on -->`, or `clichefix: ignore` on one line (`clichefix: ignore-next` for the next one). Code and block quotes are skipped by default.

## Automatic checks

To check texts in every pull request, add the GitHub Action:

```yaml
- uses: actions/checkout@v4
  with: {fetch-depth: 0}                # needed for diff-base and check-commits
- uses: KazKozDev/clichefix@main        # no release tag yet
  with:
    paths: "docs README.md"
    fail-above: 60
    format: github                      # annotations on the changed lines
    diff-base: origin/main              # only lines changed in the pull request
    check-pr-body: true                 # also the pull request description
```

Add `check-commits: true` to also check every commit message. Give it a separate step: inside one step, a failed files check stops the rest.

To check before every commit, use the pre-commit hooks `clichefix` (staged `.md`, `.txt`, `.rst` files) and `clichefix-commit-msg` (the commit message).

For coding agents there are a Claude Code plugin, a Cursor rule and an MCP server: [docs/agents.md](docs/agents.md).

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

## More

[Detectors](docs/detectors.md) · [output format](docs/json-output.md) · [architecture](docs/architecture.md) · [marker format](docs/marker-schema.md) · [evidence behind the dictionary](docs/evidence-base.md)

## License

MIT, see [LICENSE](LICENSE). The evaluation texts in `eval/corpus/` are not in the repository and keep their own licences.
