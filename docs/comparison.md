# Comparison with similar tools

Run on 10 December 2026 with `eval/compare_tools.py`, on the same 350 texts as everything else (160 human, 190 from
five models; [corpus-checks.md](corpus-checks.md)). Tools were installed from PyPI into a separate environment after
reading their source (no network or process calls in either); default settings, no tuning on our texts.

| | clichefix 0.1.0 | slop-guard 0.5.0 | defluff 0.1.2 |
|---|---|---|---|
| licence | MIT | MIT | MIT |
| needs a model or network | no (optional classifier, off by default) | no | no |
| what it is | marker dictionary (292) + whole-text signals | 24 rule types: 80 words, 98 phrases, formatting, rhythm, repeated phrases | one lexicon of 172 entries (+ 8 topic packs), density of flagged words |
| output | 0-100 (higher = more template), flagged places with reasons and replacements, HTML report | 0-100 (**lower** = more slop), violations with advice | slop score 0-1, spans, categories |
| also does | `--fix`, anti-prompt, folder check, `diff`, config, pre-commit hook, Action | MCP server | MCP server, user and project lexicon overlays |
| English only | yes | yes | yes |

Facts in the table come from the packages' metadata and code. "Higher/lower" matters when you set a CI threshold.

## How well each separates human from model texts

AUC is the chance that a model text scores above a human text (0.5 = coin flip, 1 = perfect). "Caught at 5% FP" is the
share of model texts above the score that only 5% of human texts reach; the cut-off is chosen on the same texts for
every tool.

| texts | tool | AUC | caught at 5% FP | caught at 10% FP |
|---|---|---|---|---|
| all (160 / 190) | clichefix, genre mode | 0.796 | 44% | 53% |
| | clichefix, general mode | 0.799 | 33% | 48% |
| | slop-guard | 0.425 | 9% | 12% |
| | defluff | 0.411 | 3% | 4% |
| holdout (41 / 57) | clichefix, genre mode | 0.745 | 39% | 46% |
| | slop-guard | 0.549 | 12% | 19% |
| | defluff | 0.455 | 0% | 2% |

By model (AUC, all texts): clichefix 0.65 claude, 0.71 gpt, 0.77 grok, 0.87 gemini, 0.87 deepseek; slop-guard 0.24, 0.25,
0.40, 0.46, 0.62; defluff 0.32, 0.32, 0.37, 0.49, 0.48.

## How to read this

- **Not a fair test of what the other tools are for.** They look for filler and formulaic patterns in any text and
  never claim to tell human from model. A human README full of bold labels or a speech with stock phrases is a real
  finding for them. Our measure asks something else: does the score go up for model text?
- **clichefix has an advantage.** Its weights, thresholds and signals were fitted on the `dev` part of this very
  corpus; the other two were not. The holdout is a better yardstick, but it was looked at while we built a signal,
  so even there our number is optimistic. They also were never tuned for recent models: today's models mostly avoid the
  classic buzzwords, and AUC below 0.5 means the human texts here (docs, fiction, speeches) trip their rules more often
  than the model texts do.
- **Our genre mode is told the text type**, which the others cannot be; general mode removes that: 0.799 overall.
- `deslop`: not compared. The package of that name on PyPI rewrites text by calling Claude (needs an API key, and is a
  rewriter, not a scorer). `dslop` (a Rust program) was not run because it ships as a prebuilt binary we could not
  read first.

Reproduce: install the other tools in their own environment, then
`python eval/compare_tools.py score slop-guard eval/results/cmp_slop-guard.csv` (same for `defluff`) and
`python eval/compare_tools.py report eval/results/cmp_*.csv`.
