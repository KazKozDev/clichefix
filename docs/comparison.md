# Comparison with similar tools

State on 10 December 2026. Stars, licences and dates come from the GitHub API; features come from each tool's README
(and, for slop-guard and defluff, from its code and `--help`). "Not run" means we read about it but did not run it on our
corpus. Where a cell says "not checked" we did not look. Stars change daily.

## Tools that check or score prose

| tool | stars | licence | form | runs offline, no LLM | score | fixes text itself | run on our corpus |
|---|---|---|---|---|---|---|---|
| **clichefix** (this project) | none yet, unpublished | MIT | Python CLI and library | yes | 0-100, higher = more template; places, reasons, replacements; HTML report | only safe fixes (invisible characters, no-break spaces, `utm_*`); wording is left to you; can write an anti-prompt for an LLM | yes, see below |
| [slop-guard](https://github.com/eric-tramel/slop-guard) | 174 | MIT | Python CLI (`sg`), MCP server | yes | 0-100, **100 = clean**; violations with advice | no | yes |
| [defluff](https://github.com/ahmedak/defluff) | 3 | MIT | Python CLI, API, MCP server | yes | 0-1 density of flagged words; spans; user and project lexicon overlays | no | yes |
| [slopvac](https://github.com/slopvac/slopvac) | 17 | Apache-2.0 | package installed with uv (on PyPI); lints prose and source-code comments; needs [Vale](https://vale.sh) 3.18+ for a full run | yes for the deterministic checks (it also describes an optional semantic review, not read) | 0-100 and density per 100 words; profiles; CI exit codes | agents apply fixes with its CLI output | 0.336 (Vale 3.30.0, Markdown input; run 11.12.2026) |
| [dslop](https://github.com/aaazzam/dslop) | 8 | Apache-2.0 | CLI, `pip install dslop` (a Rust program shipped as a platform wheel) | yes | flags patterns and statistical tells (uniform sentence rhythm, flat word frequencies) | no | not run (compiled, unread) |
| [unsloppify](https://github.com/petems/unsloppify) (petems) | 0 | MIT | Python CLI for Markdown plus a Claude Code skill | CLI yes; the skill uses an LLM | report, exit 1 on findings | `--fix` for safe deterministic fixes | not run |
| [slop-chop](https://github.com/dcadolph/slop-chop) | 5 | MIT | Go CLI, GitHub Action, web page; optional model rewrite with an Anthropic key | yes (rewrite excluded) | density score, `--why` per finding | yes, `fix` rewrites in place | 0.499 (`score`, v0.55.1; run 11.12.2026) |
| [vale-ai-tells](https://github.com/tbhb/vale-ai-tells) | 155 | MIT | Vale package for technical docs, plus 15 commit-message rules | yes | Vale alerts, no single score | no | not run |
| [vale-llm-slop](https://github.com/Syntaf/vale-llm-slop) | 36 | not detected by GitHub | Vale styles based on ASD-STE100 simple English | yes | Vale alerts | no | not run |

## Tools that ask an LLM to do the work

| tool | stars | licence | what it is |
|---|---|---|---|
| [unslop](https://github.com/MohamedAbdallah-14/unslop) | 208 | MIT | plugin for Claude Code and other assistants; a regex mode that runs offline and an LLM rewrite mode; five modes; keeps code and URLs byte-exact |
| [slopbuster](https://github.com/gabelul/slopbuster) | 49 | MIT | skill with 152 patterns, two passes (remove, then add voice), its own 0-10 score |
| [deslop-text](https://github.com/adamdunkels/deslop-text) | 23 | MIT | agent skill: 53 checks run by the model, with rewrite suggestions |
| [unsloppify](https://github.com/woerndl/unsloppify) (woerndl) | 32 | not detected by GitHub | skill and a short block for `CLAUDE.md`; the model audits and rewrites |
| [AI Slop Detector](https://github.com/FeedHive/ai-slop-detector) | 121 | MIT | 120 patterns in 9 categories as a list for your AI, a skill, and a page on the vendor's site to paste a draft into; says it does not tell human from AI |

Not listed: tools for code slop (slop-scan, AI-SLOP-Detector), for pull requests (anti-slop), and `deslop` on PyPI, which
rewrites by calling Claude.

## What is different, and what is not

- **Measured error rates on a stated corpus.** The README of slop-chop says outright that nobody has yet checked whether
  its score ranks text like human readers do, and unslop says its humanness claim rests on an LLM judge. We publish false
  positives and true positives with intervals for our own score and have run two of the others on the same texts
  (below). We did not look for such numbers in the other READMEs, so we do not claim none exist.
- **Evidence grade per marker** (measured, vendor data, editor consensus, from memory) and a list of which markers our
  corpus does and does not support. Not checked in the other tools.
- **Whole-text signals** (sentence rhythm, vocabulary richness, repeated devices) next to the word and phrase lists.
  slop-guard and dslop also have rhythm-type rules.
- **Text types.** Modes for docs, business, fiction and social text change the weights.
- **Now at parity on features (10.12.2026), not on maturity.** clichefix has a text-rewrite option (`--fix-words` for a short
  safe list, `clichefix rewrite` through an LLM with your own key), a Vale style export, an MCP server, an in-browser page,
  `init` for agent setup, GitHub annotations and SARIF output and a changed-lines-only check. Those were added after the
  comparison and are tested here, but none of them has real users yet, the GitHub Action and pre-commit hook have not been
  run on a real repository, and the MCP server has not been tried in a particular client.
- **Still not ahead.** clichefix is unpublished and has no users, and is English only like all of them. Their rewriters use
  far more of the model than our `--fix-words` list, and slopvac's Vale integration is its core, ours is an export.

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
| | slopvac | 0.336 | 1% | 4% |
| | slop-chop | 0.499 | 5% | 9% |
| holdout (41 / 57) | clichefix, genre mode | 0.745 | 39% | 46% |
| | slop-guard | 0.549 | 12% | 19% |
| | defluff | 0.455 | 0% | 2% |
| | slopvac | 0.352 | 0% | 4% |
| | slop-chop | 0.445 | 2% | 5% |

By model (AUC, all texts): clichefix 0.65 claude, 0.71 gpt, 0.77 grok, 0.87 gemini, 0.87 deepseek; slop-guard 0.24, 0.25,
0.40, 0.46, 0.62; defluff 0.32, 0.32, 0.37, 0.49, 0.48; slopvac 0.16, 0.08, 0.30, 0.47, 0.48; slop-chop 0.33, 0.33, 0.38, 0.65, 0.62.

## How to read this

- **Not a fair test of what the other tools are for.** They look for filler and formulaic patterns in any text and
  never claim to tell human from model. A human README full of bold labels or a speech with stock phrases is a real
  finding for them. Our measure asks something else: does the score go up for model text?
- **clichefix has an advantage.** Its weights, thresholds and signals were fitted on the `dev` part of this very
  corpus; the other four were not. The holdout is a better yardstick, but it was looked at while we built a signal,
  so even there our number is optimistic. They also were never tuned for recent models: today's models mostly avoid the
  classic buzzwords, and AUC below 0.5 means the human texts here (docs, fiction, speeches) trip their rules more often
  than the model texts do.
- **A fresh set exists, and it was read once.** `eval/corpus_fresh/` holds 40 texts that were never used to tune
  anything: 20 human (before 2022-11-30, open licences, 4 per genre, 2 written by language learners) and 20 from one model
  (DeepSeek, answers to 20 new tasks, 4 per genre). clichefix in genre mode: AUC 0.841 (95% interval 0.71-0.96); at
  threshold 40, 15% of human texts flagged (3 of 20) and 70% of model texts. The interval is wide, so this agrees with
  the holdout (0.745) and the whole corpus (0.796) but does not narrow them. One model only, and the other tools were
  not run on it. Fiction is the weak spot: no model fiction text reached 40 (AUC 1.0 only because human fiction scored
  lower still).
- **Our genre mode is told the text type**, which the others cannot be; general mode removes that: 0.799 overall.
- `deslop`: not compared. The package of that name on PyPI rewrites text by calling Claude (needs an API key, and is a
  rewriter, not a scorer). `dslop` (a Rust program) was not run because it ships as a prebuilt binary we could not
  read first.

Reproduce: install the other tools in their own environment, then
`python eval/compare_tools.py score slop-guard eval/results/cmp_slop-guard.csv` (same for `defluff`; `slopvac` and `slop-chop` are run as programs, see the header of `eval/compare_tools.py`) and
`python eval/compare_tools.py report eval/results/cmp_*.csv`.
