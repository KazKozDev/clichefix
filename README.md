# clichefix — Python linter for AI slop and LLM cliches in English text

Text written by ChatGPT, Claude and other LLMs is easy to spot: the same stock phrases keep coming back, and the text sounds templated. Readers notice them and trust the text less, as if the author did not put in the effort. Reading a draft for these by eye is slow, and after a while you stop seeing them yourself.

clichefix does that read-through for you. It shows where the text sounds like ChatGPT or another LLM, which overused words and phrases give it away (*delve*, *leverage*, "it's not X, it's Y"), and suggests plainer wording. Then you edit the text yourself, or ask the model to rewrite it using a "do not use these words" list that clichefix makes. It can also apply the safe fixes for you.

![The clichefix web page: a draft is pasted, stock phrases are highlighted with a score, a menu swaps stock words and the score drops](https://raw.githubusercontent.com/KazKozDev/clichefix/main/docs/img/demo.gif)

Offline by default · 307 markers with reasons · Open source

## Try it

```bash
pip install git+https://github.com/KazKozDev/clichefix
clichefix check draft.txt
```

You get every flagged place with the reason and a plainer wording, then a score from 0 (clean) to 100. No terminal? Double-click `start-clichefix.command` (macOS) or run `./start-clichefix.sh` (Linux): it opens the web page from the picture above and uploads nothing.

### Second opinion in the web page

The page's settings hold a **Second opinion (Binoculars)** switch, off by default. It needs the page started by `start-clichefix.sh`, which also starts a small local helper; the panel downloads the same two models `--predictability` uses (about 10 GB, once) and then shows the Binoculars number next to the score, with what it means in plain words. The score never changes. Nothing leaves your computer. Details: [docs/web.md](docs/web.md).

## What you can do with it

- **Clean up a draft.** `clichefix check draft.txt --fix` applies the safe fixes, `--fix-words` swaps stock words for plain ones.
- **Check docs and pull requests automatically.** A GitHub Action, a pre-commit hook and a commit-message check keep clichés out of your repository.
- **Make the model avoid its own clichés.** `--anti-prompt` prints a "do not use these words" list for your next prompt. Coding agents can call clichefix through an MCP server, a Claude Code plugin or a Cursor rule.

All commands, settings and setup: [docs/usage.md](docs/usage.md). Agents: [docs/agents.md](docs/agents.md).

## Does the score mean anything?

We tested it on 160 texts written by people before ChatGPT and 190 written by five LLMs.

![Share of human and model texts flagged at score 15, 40 and 70, with 95% intervals](docs/img/scores.jpg)

- **A low score proves nothing.** Nearly half of human texts score 15 or more.
- **A high score is worth a look, not an accusation.** Only 6% of human texts score 40 or more.
- **Some LLMs are caught far better than others.** 66% of DeepSeek and Gemini texts score 40 or more, but only 29–38% of Claude, GPT and Grok texts.
- **The test is not clean.** On a held-back part the tool tells the two groups apart worse (AUC 0.75 against 0.82), and we had seen that part while building it.

Details: [docs/corpus-checks.md](docs/corpus-checks.md).

## How it compares

![Comparison with similar tools: form, score, fixes and AUC on our corpus](docs/img/comparison.jpg)

We ran four similar tools on the same texts. On 252 dev texts (119 human, 133 model), clichefix in genre mode reaches AUC 0.820, against 0.377 for slop-guard 0.5.0, 0.395 for defluff 0.1.2 and 0.334 for slopvac 2.18.1. Its weights were tuned on those texts; the others were not. On a public RAID slice nobody tuned on (1000 human and 1000 model texts from 2022–2023 chat models), slop-guard 0.5.0 did better: AUC 0.871 against 0.696 for clichefix in auto mode — but it flagged 405 of the 1000 human texts at its own cut, against 68 for clichefix. A low number does not mean the others are bad: they answer a different question. Details: [docs/comparison.md](docs/comparison.md), including the [public RAID slice](docs/comparison.md#public-benchmark-raid-13-december-2026).

## What sets it apart

- Every marker carries an evidence grade: A (measured), B (vendor data), C (editor consensus) or D (from memory).
- Text modes score the same text differently: general, academic, business, fiction, social and docs change the category weights (academic also moves the flag cut); `auto` guesses the mode.
- Counter-signals for human writing — plain constructions such as "very", "perhaps" and "in order to" — subtract from the score.
- Every finding comes with a reason and, where the dictionary has one, a plainer replacement; `--fix` applies the safe mechanical fixes, `--fix-words` swaps stock words, and `--anti-prompt` prints a "do not use these words" list.
- Git-aware checks: `--diff-base REV` scores only changed lines, `--format github` writes pull-request annotations, and there is a GitHub Action, a pre-commit hook and a commit-message check.
- It also runs as a single offline web page (`clichefix.html`, nothing is uploaded) and as an MCP server for coding agents.
- Optional second opinions do not change the hand score: `--predictability` reports a Binoculars number from two local models, and the web page shows that number in its settings panel. `--score logistic` prints the frozen batch-1 logistic score next to the hand score; the web page always shows that same number beside the hand score.
- A plain-language verdict under those scores says how many of the hand score, the logistic score and, when it is there, Binoculars agree, plus how often that pattern showed up on 252 dev texts and about what share of those texts were the wrong kind. The dev set is about half and half, so a different mix would change that share. It is not proof of who wrote the text. The command line prints it with `--score logistic` or `--predictability`. The web page always shows it.

## Is it an AI text detector?

Not quite. If you came looking for an AI text detector: clichefix does the closest honest thing. It shows which phrases sound like an LLM and why, but it cannot prove who wrote a text. The score says how templated a text sounds, and people write that way too.

Other limits: English only. Not on PyPI yet. Windows is untested.

<div align="center">

![macOS](https://img.shields.io/badge/macOS-333?style=flat-square&logo=apple&logoColor=fff) ![Linux](https://img.shields.io/badge/Linux-333?style=flat-square&logo=linux&logoColor=fff)

[![Tests](https://github.com/KazKozDev/clichefix/actions/workflows/ci.yml/badge.svg)](https://github.com/KazKozDev/clichefix/actions/workflows/ci.yml) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue?style=flat-square) [![License: MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)

[Usage](docs/usage.md) · [Issues](https://github.com/KazKozDev/clichefix/issues) · [License](LICENSE) · [Architecture](docs/architecture.md) · [Detectors](docs/detectors.md) · [Agents](docs/agents.md) · [LinkedIn](https://www.linkedin.com/in/kazkozdev)

</div>
