# clichefix — Python linter for AI slop and LLM cliches in English text

clichefix is a Python library and linter that finds AI slop: the stock phrases that make text written by ChatGPT, Claude and other LLMs sound templated.

Such text is easy to spot: the same stock phrases keep coming back. Readers notice them and trust the text less, as if the author did not put in the effort. Reading a draft for these by eye is slow, and after a while you stop seeing them yourself.

clichefix does that read-through for you. It shows where the text sounds like ChatGPT or another LLM, which overused words and phrases give it away (*delve*, *leverage*, "it's not X, it's Y"), and suggests plainer wording. Then you edit the text yourself, or ask the model to rewrite it using a "do not use these words" list that clichefix makes. It can also apply the safe fixes for you.

![The clichefix web page: a draft is pasted, stock phrases are highlighted with a score, a menu swaps stock words and the score drops](https://raw.githubusercontent.com/KazKozDev/clichefix/main/docs/img/demo.gif)

Offline by default · 292 markers with reasons · Open source

## Try it

```bash
pip install git+https://github.com/KazKozDev/clichefix
clichefix check draft.txt
```

You get every flagged place with the reason and a plainer wording, then a score from 0 (clean) to 100. No terminal? Double-click `start-clichefix.command` (macOS) or run `./start-clichefix.sh` (Linux): it opens the web page from the picture above and uploads nothing.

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

We ran four similar tools on the same texts. A low number does not mean the others are bad: they answer a different question. Details: [docs/comparison.md](docs/comparison.md).

## Is it an AI text detector?

Not quite. If you came looking for an AI text detector: clichefix does the closest honest thing. It shows which phrases sound like an LLM and why, but it cannot prove who wrote a text. The score says how templated a text sounds, and people write that way too.

Other limits: English only. Not on PyPI yet. Windows is untested.

<div align="center">

![macOS](https://img.shields.io/badge/macOS-333?style=flat-square&logo=apple&logoColor=fff) ![Linux](https://img.shields.io/badge/Linux-333?style=flat-square&logo=linux&logoColor=fff)

[![Tests](https://github.com/KazKozDev/clichefix/actions/workflows/ci.yml/badge.svg)](https://github.com/KazKozDev/clichefix/actions/workflows/ci.yml) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue?style=flat-square) [![License: MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)

[Usage](docs/usage.md) · [Issues](https://github.com/KazKozDev/clichefix/issues) · [License](LICENSE) · [Architecture](docs/architecture.md) · [Detectors](docs/detectors.md) · [Agents](docs/agents.md) · [LinkedIn](https://www.linkedin.com/in/kazkozdev)

</div>
