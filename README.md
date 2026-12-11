# clichefix

Finds stock phrases, formatting habits and structural patterns typical of LLM-written English, says why each one stands out, and suggests a plainer wording. It can also apply safe fixes and write an instruction that tells the model what to avoid.

> **An editing aid, not an AI detector.** The score shows how templated a text sounds, not who wrote it.

Take a draft:

```text
In today's fast-paced world, it is crucial to leverage robust tools.
```

```bash
clichefix check draft.txt
```

```text
In today's fast-paced (phrasal): Empty opener that says nothing.  ->  (delete) start with the actual topic
fast-paced (lexical): Adjective from the LLM vocabulary: inflated or empty evaluation.  ->  busy, fast
crucial (lexical): Adjective from the LLM vocabulary: inflated or empty evaluation.  ->  important, needed
leverage (lexical): Verb from the LLM vocabulary: used far more than in human writing.  ->  use
robust (lexical): Adjective from the LLM vocabulary: inflated or empty evaluation.  ->  strong, reliable
Score: 43/100 (noticeable), 11 words, 5 hits
```

Each line is a flagged place: the text, its kind, the reason and a plainer wording. The score runs from 0 (clean) to 100; under 150 words it is less reliable.

## Install

```bash
pip install git+https://github.com/KazKozDev/clichefix     # not on PyPI yet
```

Add `[rich]` for coloured output. For development: `pip install -e ".[dev]"` from a clone.

## No terminal?

Double-click `start-clichefix.command` (macOS, first time: right-click, Open), `start-clichefix.bat` (Windows, untested) or run `./start-clichefix.sh` (Linux). It opens a web page in your browser; nothing is uploaded ([docs/web.md](docs/web.md)).
It needs Python 3.11+. Without Python or internet it opens the ready-made `clichefix.html` from the same folder.

## Use

```bash
clichefix check draft.txt
```

More commands, by group (click to open):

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

Put `.clichefix.toml` in your project (`clichefix init` creates one) or a `[tool.clichefix]` table in `pyproject.toml`:

```toml
mode = "docs"                          # general, business, fiction, social, docs, or "auto"
era = "gpt5"                           # model era of your texts, or a date like 2025-03
fail_above = 40                        # exit code 1 above this score
skip_quotes = "block"                  # none | block | all
disable = ["lex-moreover", "format"]   # marker ids or categories to switch off
allow = ["robust", "game plan"]        # words that are never flagged
```

Skip text with `<!-- clichefix: off -->` ... `<!-- clichefix: on -->`, or `clichefix: ignore` on one line (`clichefix: ignore-next` for the next one). Code and block quotes are skipped by default.

## CI, pre-commit and agents

GitHub Action:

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

`check-commits: true` checks every commit message, but give it its own step: a failed step stops the job.

pre-commit hooks: `clichefix` (staged `.md`, `.txt`, `.rst` files) and `clichefix-commit-msg`.

Claude Code plugin, Cursor rule and MCP server: [docs/agents.md](docs/agents.md).

## How well does it work

Measured on our own texts: 160 written by people before ChatGPT and 190 from five models. These numbers are for the part used to tune the tool (119 human, 133 model texts).

![Share of human and model texts flagged at score 15, 40 and 70, with 95% intervals](docs/img/scores.jpg)

- **A low score proves nothing.** Nearly half of human texts reach 15. A score of 40 or more is rare in human texts (6%): worth a look, not an accusation.
- **Models differ.** 66% of DeepSeek and Gemini texts reach 40, 29–38% of Claude, GPT and Grok texts.
- **Not independently tested.** Separation (AUC) is 0.82 on the tuning part and 0.75 on a held-back part that was seen while building the tool.
- **Weak spots:** fiction. Most of the 292 markers occur fewer than five times in our corpus, so their weights come from published word lists. Non-native writers were not flagged more often (4% against 7% at 40), but that rests on 23 essays.

Details: [docs/corpus-checks.md](docs/corpus-checks.md).

## Compared with similar tools

![Comparison with similar tools: form, score, fixes and AUC on our corpus](docs/img/comparison.jpg)

A low AUC is not a verdict on the others: they answer a different question (is there filler in this text, whoever wrote it). Details: [docs/comparison.md](docs/comparison.md).

## More

[Detectors](docs/detectors.md) · [output format](docs/json-output.md) · [architecture](docs/architecture.md) · [marker format](docs/marker-schema.md) · [evidence behind the dictionary](docs/evidence-base.md)

## License

MIT, see [LICENSE](LICENSE). The evaluation texts in `eval/corpus/` are not in the repository and keep their own licences.
