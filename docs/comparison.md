# Comparison with similar tools

State on 10 December 2026. Stars, licences and dates come from the GitHub API, features from each tool's README (for slop-guard and defluff also from the code and `--help`). Stars change daily.

"Run on our corpus" means we ran the tool on the same texts as clichefix. "Not run" means we read about it only.

![Comparison with similar tools: form, score, fixes and AUC on our corpus](img/comparison.jpg)

## Tools that check or score text

| tool | stars | licence | form | score | fixes text itself | run on our corpus |
|---|---|---|---|---|---|---|
| **clichefix** (this project) | 0 (just published) | MIT | Python CLI and library, web page | 0–100, higher = more templated; places, reasons, replacements; HTML report | safe fixes only (invisible characters, no-break spaces, `utm_*`); can write a "do not use these words" list | yes, below |
| [slop-guard](https://github.com/eric-tramel/slop-guard) | 174 | MIT | Python CLI (`sg`), MCP server | 0–100, **100 = clean**; violations with advice | no | yes |
| [defluff](https://github.com/ahmedak/defluff) | 3 | MIT | Python CLI, API, MCP server | 0–1 density of flagged words; user and project lexicons | no | yes |
| [slopvac](https://github.com/slopvac/slopvac) | 17 | Apache-2.0 | package installed with uv; lints prose and code comments; needs [Vale](https://vale.sh) 3.18+ for a full run | 0–100 and density per 100 words; profiles; CI exit codes | agents apply fixes from its output | yes (Vale 3.30.0, Markdown, run 11.12.2026) |
| [dslop](https://github.com/aaazzam/dslop) | 8 | Apache-2.0 | CLI (a Rust program shipped as a platform wheel) | flags patterns and statistical tells (uniform rhythm, flat word frequencies) | no | not run (compiled, unread) |
| [unsloppify](https://github.com/petems/unsloppify) (petems) | 0 | MIT | Python CLI for Markdown, plus a Claude Code skill | report, exit 1 on findings | `--fix` for safe fixes | not run |
| [slop-chop](https://github.com/dcadolph/slop-chop) | 5 | MIT | Go CLI, GitHub Action, web page; optional rewrite with an Anthropic key | density score, `--why` per finding | yes, `fix` rewrites in place | yes (`score`, v0.55.1, run 11.12.2026) |
| [vale-ai-tells](https://github.com/tbhb/vale-ai-tells) | 155 | MIT | Vale package for technical docs, plus 15 commit-message rules | Vale alerts, no single score | no | not run |
| [vale-llm-slop](https://github.com/Syntaf/vale-llm-slop) | 36 | not detected by GitHub | Vale styles based on simple English (ASD-STE100) | Vale alerts | no | not run |

Except slop-chop's rewrite, all of these run offline without an LLM. (slopvac also describes an optional semantic review that we did not read.)

## Tools where an LLM does the work

| tool | stars | licence | what it is |
|---|---|---|---|
| [unslop](https://github.com/MohamedAbdallah-14/unslop) | 208 | MIT | plugin for Claude Code and other assistants: an offline regex mode and an LLM rewrite mode, five modes, keeps code and URLs byte-exact |
| [slopbuster](https://github.com/gabelul/slopbuster) | 49 | MIT | skill with 152 patterns, two passes (remove, then add voice), its own 0–10 score |
| [deslop-text](https://github.com/adamdunkels/deslop-text) | 23 | MIT | agent skill: 53 checks run by the model, with rewrite suggestions |
| [unsloppify](https://github.com/woerndl/unsloppify) (woerndl) | 32 | not detected by GitHub | skill and a short block for `CLAUDE.md`; the model audits and rewrites |
| [AI Slop Detector](https://github.com/FeedHive/ai-slop-detector) | 121 | MIT | 120 patterns in 9 categories as a list for your AI, a skill, and a page to paste a draft into; says it does not tell human from AI |

Not listed: tools for code (slop-scan, AI-SLOP-Detector), for pull requests (anti-slop), and `deslop` on PyPI, which rewrites by calling Claude.

## What is different about clichefix

- **Error rates on a stated corpus.** We publish false positives and true positives with intervals. slop-chop's README says nobody has yet checked whether its score ranks text like human readers do, and unslop says its humanness claim rests on an LLM judge. We ran two more of the other tools on the same texts (below). We did not look for such numbers in the other READMEs, so we do not claim none exist.
- **Evidence grade per marker** (measured, vendor data, editor consensus, from memory), and a list of which markers our corpus supports. Not checked in the other tools.
- **Whole-text signals** (sentence rhythm, vocabulary richness, repeated devices) next to the word lists. slop-guard and dslop also have rhythm rules.
- **Kinds of text.** Modes for docs, business, fiction and social text change the weights.

## Where clichefix is not ahead

- It has just been published and has no users. Like all of them, it is English only.
- Feature parity is recent (10 December). It has a rewrite option (`--fix-words`, and `clichefix rewrite` through an LLM with your own key), a Vale export, an MCP server, a browser page, `init` for agent setup, GitHub annotations and SARIF output, and a changed-lines-only check. All of these are tested here. The GitHub Action and the pre-commit hooks have run on a real repository (11 December); the MCP server has not been tried in a particular client.
- Other tools' rewriters use far more of the model than our `--fix-words` list. Vale integration is slopvac's core; for us it is an export.

## Dev split, 13 December 2026

**In short:** On the 252 main-corpus dev texts (119 human, 133 model), slop-guard 0.5.0, defluff 0.1.2 and slopvac 2.18.1 still score human text as more "slop" than model text. Their AUCs are 0.377, 0.395 and 0.334. clichefix in genre mode is 0.820 on the same texts. deslop 0.2.0 was not run: the command only rewrites through Claude Opus 4.5 and reads `ANTHROPIC_API_KEY`. It returns no score.

The score direction is the one in `eval/compare_tools.py` (higher means more slop). slop-guard and slopvac publish 100 as clean, so those scores are flipped. "Caught at 5% FP" is the share of model texts above a cut that lets 5% of these human texts through. "Own flag" is the tool's published rule, and the human column is the false alarms.

| tool | AUC | caught at 5% FP | own flag, human | own flag, model | seconds |
|---|---:|---:|---:|---:|---:|
| clichefix, genre mode | 0.820 | 45% | 7/119 | 68/133 | 29.4 |
| slop-guard 0.5.0 | 0.377 | 6% | 76/119 | 58/133 | 0.8 |
| defluff 0.1.2 | 0.395 | 5% | 0/119 | 0/133 | 0.3 |
| slopvac 2.18.1 | 0.334 | 2% | 100/119 | 95/133 | 114.6 |

Own rules: clichefix flags a text at noticeable or worse (fiction from 29, every other genre from 40). slop-guard flags when its own score is under 80 (below the clean band). defluff flags when `slop_score` is above 0.08. slopvac flags when `passed` is false. defluff's highest score here is 0.0176, so its cut flags no text. On the flipped 0–100 scale the human mean is 0.19 and the model mean is 0.12.

Phrases the tool marked in a human text that clichefix did not mark:

- slop-guard: "triadic" (structural), "notable" (slop word), "certainly" (tone), "in addition" (slop phrase), and the weasel pair that begins with "studies".
- defluff: "clearly" (hedge), "utilize" (corporate), "certainly" (ai-vocab), "in terms of" (transition), "not just in our culture,but" (rhetoric).
- slopvac: "Even" (sentence length), "20th" (ordinal), "vast" (vague quantifier), "Todo" (status word), "grey" (spelling). All five are from human texts.

Wall time covers all 252 texts. slopvac called Vale 3.31.0. AUC and the 5% column match the dev rows from the earlier saved scores. Holdout texts were not opened.

## How well each separates human from model texts

AUC is the chance that a model text scores above a human text (0.5 = coin flip, 1 = perfect). "Caught at 5% FP" is the share of model texts above the score that only 5% of human texts reach. The cut-off is chosen on the same texts for every tool.

| texts | tool | AUC | caught at 5% FP | caught at 10% FP |
|---|---|---|---|---|
| all (160 human / 190 model) | clichefix, genre mode | 0.796 | 44% | 53% |
| | clichefix, general mode | 0.799 | 33% | 48% |
| | slop-guard | 0.425 | 9% | 12% |
| | defluff | 0.411 | 3% | 4% |
| | slopvac | 0.336 | 1% | 4% |
| | slop-chop | 0.499 | 5% | 9% |
| held-back part (41 / 57) | clichefix, genre mode | 0.745 | 39% | 46% |
| | slop-guard | 0.549 | 12% | 19% |
| | defluff | 0.455 | 0% | 2% |
| | slopvac | 0.352 | 0% | 4% |
| | slop-chop | 0.445 | 2% | 5% |

By model (AUC, all texts):

| tool | claude | gpt | grok | gemini | deepseek |
|---|---|---|---|---|---|
| clichefix | 0.65 | 0.71 | 0.77 | 0.87 | 0.87 |
| slop-guard | 0.24 | 0.25 | 0.40 | 0.46 | 0.62 |
| defluff | 0.32 | 0.32 | 0.37 | 0.49 | 0.48 |
| slopvac | 0.16 | 0.08 | 0.30 | 0.47 | 0.48 |
| slop-chop | 0.33 | 0.33 | 0.38 | 0.65 | 0.62 |

## On a public benchmark (RAID)

**In short:** with the 5% rule that other detectors are measured by, clichefix catches 18% of the model texts in the slice we checked: 59% for one chat-tuned model, 4 to 13% for plain base models. Paraphrasing is the only attack that clearly hurts it. The slice is one genre and older models only, so the number is a point of comparison, not a verdict. The details follow.

RAID (Dugan et al., ACL 2024) is the shared benchmark that detector papers report on, with one rule: set the threshold so that 5% of the human texts are flagged, then count the model texts above it. `eval/raid_check.py` repeats that rule for clichefix (general mode, no model, no network). Run on 12 December 2026 on **one slice only**: the first Parquet file of the labelled train set (209 MB), which holds the *abstracts* domain and six generators (GPT-2, Llama-chat, Mistral, Mistral-chat, MPT, MPT-chat), 1766 clean human texts. No ChatGPT, GPT-4 or other domains. Threshold: score above 38, which flagged 4.9% of the human texts.

| generator | texts | caught |
|---|---|---|
| Llama-chat | 300 | 59% |
| GPT-2 | 300 | 13% |
| Mistral-chat | 300 | 13% |
| MPT | 300 | 9% |
| MPT-chat | 300 | 8% |
| Mistral | 300 | 4% |
| **all** | 1800 | **18%** |

- **Low, and expected.** The dictionary is built from the habits of chat assistants of 2023-2026 (*delve*, *tapestry*, "it's not X, it's Y"). Plain base models (GPT-2, Mistral, MPT) do not write like that, so clichefix sees almost nothing in them. Only Llama-chat, which is tuned to sound like an assistant, is caught often (59%). RAID's texts come from 2023-2024 and older models, so this number is a point of comparison with other detectors, not a measure of how clichefix does on current models; the corpus checks in [corpus-checks.md](corpus-checks.md) are that.
- **Attacks** (same threshold, 150 model and 150 human texts each, a different sample from the clean 18%, so the comparison is rough). Paraphrase takes the catch rate down to 5%, the one attack that clearly hurts. Misspellings, deleted articles, numbers, paragraph breaks, spacing, case, British spelling and synonym swaps all stay at 19-26%, none below the clean rate.
- **The homoglyph row is not a detection.** It shows 91% caught, but 100% of the attacked *human* texts are flagged too: RAID swaps so many letters that every text carries many mixed-alphabet words, and the `det-homoglyph` finding fires on all of them. clichefix reports the disguise, not who wrote the text (see [corpus-checks.md](corpus-checks.md)).
- **Not done.** Other detectors were not run on this slice, so there is no side-by-side table. Nothing was submitted to the RAID leaderboard: that is a public submission and needs the 1.2 GB unlabelled test set. Only English prose is used (Czech, German and code are dropped), and one domain is not RAID's eleven.

### More of RAID: four domains and eleven generators

**In short:** on the whole labelled training part we downloaded (about 2.3 million texts, four domains) clichefix catches 10% of the model texts in abstracts, 12% in poetry, 25% in news and 30% in books. The picture is not "weak everywhere": it catches 72 to 90% of ChatGPT and GPT-4 texts in books and news, and almost nothing from base models and older GPT-3 or Cohere texts. In abstracts even ChatGPT and GPT-4 are caught only 3 to 6% of the time, because human abstracts are formal and stiff too.

`python eval/raid_check.py FOLDER --by-domain` (December 2026): all ten files of `raid/partial-train` (about 2.4 GB, English prose only), at most 300 texts per generator and domain, a separate threshold for each domain so that 5% of its human texts (about 1,770) are flagged. No attacks in this run. Domain tables show the share of model texts above that threshold.

| domain | threshold | human flagged | model texts | caught |
|---|---|---|---|---|
| abstracts | 38 | 4.9% | 3,300 | 10% |
| books | 44 | 4.8% | 3,300 | 30% |
| news | 40 | 4.6% | 3,300 | 25% |
| poetry | 42 | 4.8% | 1,800 | 12% |

| generator | abstracts | books | news | poetry |
|---|---|---|---|---|
| GPT-4 | 6% | 90% | 72% | - |
| ChatGPT | 3% | 75% | 82% | - |
| Llama-chat | 63% | 57% | 45% | 25% |
| Mistral-chat | 11% | 60% | 33% | 11% |
| MPT-chat | 6% | 15% | 19% | 12% |
| Cohere-chat | 4% | 16% | 4% | - |
| GPT-2 | 8% | 4% | 6% | 14% |
| MPT | 8% | 3% | 5% | 5% |
| Mistral | 2% | 3% | 3% | 7% |
| Cohere | 4% | 4% | 4% | - |
| GPT-3 | 0% | 1% | 2% | - |

- **It follows the assistant style.** Chat-tuned models (ChatGPT, GPT-4, Llama-chat, Mistral-chat) are caught; plain base models are not. This is what the dictionary is built for, so it is expected, not a surprise.
- **The genre decides.** The same GPT-4 is caught 6% of the time in abstracts and 90% in books. In abstracts the human texts already carry the formal habits (*furthermore*, triads), which pushes the threshold up.
- **Limits.** Four of RAID's eleven domains (recipes, Reddit, reviews, Wikipedia and others are in parts we did not take), poetry is partial, and the generators are 2023 models; nothing newer than GPT-4. A threshold per domain is kinder than one threshold for everything. Other detectors were not run on it and nothing was submitted to the leaderboard.

## Public benchmark: RAID, 13 December 2026

**In short:** on a 2000-text stratified slice of the public RAID train split (1000 human, 1000 model; chat models only), slop-guard 0.5.0 separates best (AUC 0.871, 60.1% caught at 5% false alarms) but flags 405 of 1000 human texts at its own cut. clichefix in auto mode reaches AUC 0.696 and catches 35.9% at 5% false alarms (68 humans, 402 models flagged at its own cuts); the frozen batch-1 logistic score does not transfer (AUC 0.521). All generators are 2022–2023 models, so this says nothing about current models.

Sampling: `eval/raid_bench.py sample` streams the public `liamdugan/raid` train split and keeps attack == none, 8 English domains (abstracts, books, news, poetry, recipes, reddit, reviews, wiki), chat models only (chatgpt, gpt4, llama-chat, mistral-chat, mpt-chat, cohere-chat) plus human texts, 125 per domain per side, at least 300 words, seed 20261213. No downloads are stored; the 2000 texts live under `eval/results/raid/` (git-ignored). Repo LICENSE file: MIT. The Hugging Face dataset card front-matter says `license: mit`; the bureau report claimed CC-BY-4.0 for the data, which I could not confirm — what I found is written here. Nothing was submitted anywhere.

Scoring, same slice for all tools, `eval/raid_bench.py score` (cmp312 tool venv: slop-guard 0.5.0, defluff 0.1.2, slopvac 2.18.1; clichefix 0.1.0). TPR is the share of model texts above the cut that lets 5% of human texts through (the RAID rule). The own-cut flag columns use each tool's default: clichefix noticeable or strong (fiction 29, academic 44, else 40), logistic above 3.0396, slop-guard band != clean, defluff score > 0.08, slopvac not-passed.

| tool | AUC | TPR@5%FPR | own cut: human flagged | own cut: model flagged |
|---|---|---|---|---|
| clichefix, auto (default) | 0.696 | 35.9% | 68/1000 | 402/1000 |
| clichefix, --mode general | 0.692 | 35.3% | 71/1000 | 413/1000 |
| clichefix, logistic score | 0.521 | 9.7% | 65/1000 | 121/1000 |
| slop-guard 0.5.0 | 0.871 | 60.1% | 405/1000 | 898/1000 |
| defluff 0.1.2 | 0.574 | 19.6% | 0/1000 | 0/1000 |
| slopvac 2.18.1 | 0.407 | 3.9% | 671/1000 | 631/1000 |

AUC per domain (same 125+125 texts each):

| tool | abstracts | books | news | poetry | recipes | reddit | reviews | wiki |
|---|---|---|---|---|---|---|---|---|
| clichefix, auto | 0.636 | 0.849 | 0.701 | 0.628 | 0.491 | 0.711 | 0.838 | 0.758 |
| clichefix, general | 0.627 | 0.850 | 0.686 | 0.626 | 0.491 | 0.711 | 0.838 | 0.758 |
| clichefix, logistic | 0.441 | 0.665 | 0.468 | 0.474 | 0.411 | 0.562 | 0.571 | 0.526 |
| slop-guard | 0.774 | 0.933 | 0.869 | 0.958 | 0.956 | 0.778 | 0.912 | 0.835 |
| defluff | 0.579 | 0.569 | 0.624 | 0.596 | 0.468 | 0.558 | 0.653 | 0.625 |
| slopvac | 0.378 | 0.425 | 0.510 | 0.435 | 0.145 | 0.441 | 0.421 | 0.307 |

- **What the per-slice numbers say.** slop-guard is the only tool here that ranks RAID text well, but its own cut flags two humans in five, so its threshold is unusable as shipped. clichefix auto and general differ by 0.004 overall with near-identical per-domain curves. The frozen batch-1 logistic score (`data/logistic.json`, threshold 3.0396) is near chance on RAID: it does not travel. defluff's own cut (slop score > 0.08) never fires on this slice at all. slopvac is inverted (AUC 0.407): it flags human texts more than model texts. Recipes are chance-level for clichefix (0.491): templated human recipes read like templated model recipes.
- **Reference numbers from the RAID paper, their test split, not ours.** Table 5 of Dugan et al. reports accuracy at 5% FPR per model-by-decoding slice: Binoculars 60–100% on most slices (one slice near 0), GPTZero mostly 53–99% with one mid-30s slice and two in single digits. Those are their slices and their test split, shown here only for scale, not as a comparison with the columns above.
- **Binoculars was not run.** A timed trial on this machine put one score at ~22 seconds (MPS, flash-attention fallback missing); 300 texts would take about 2 hours, past the 1-hour budget, so it was skipped. The paper numbers above stand in for it.
- **No tuning, no submission.** Thresholds are each tool's own defaults; the only fitted number in this section is none. Nothing was sent to the RAID leaderboard.

## How to read these numbers

- **This is not a fair test of what the other tools are for.** They look for filler and formulaic patterns in any text and never claim to tell human from model. A human README full of bold labels, or a speech with stock phrases, is a real finding for them. Our measure asks something else: does the score go up for model text?
- **clichefix has an advantage.** Its weights, thresholds and signals were fitted on the `dev` part of this corpus; the other four were not. The held-back part is a better yardstick, but we looked at it while building a signal, so even there our number is optimistic. The others were also never tuned for recent models. Today's models mostly avoid the classic buzzwords, and an AUC below 0.5 means the human texts here (docs, fiction, speeches) trip their rules more often than the model texts do.
- **Our genre mode is told the kind of text**, which the others cannot be. General mode removes that advantage: 0.799 overall.
- **A fresh set was read once.** `eval/corpus_fresh/` has 40 texts that were never used to tune anything: 20 human (before 2022-11-30, open licences, 4 per genre, 2 by language learners) and 20 from one model (DeepSeek, 20 new tasks, 4 per genre). clichefix in genre mode: AUC 0.841 (95% interval 0.71–0.96); at score 40, 15% of human texts flagged (3 of 20) and 70% of model texts. The interval is wide: this agrees with the held-back part (0.745) and the whole corpus (0.796) but does not narrow them. One model only, and the other tools were not run on it. Fiction is the weak spot: no model fiction text reached 40 (AUC 1.0 there only because human fiction scored even lower).
- **Not scored:** `deslop` 0.2.0 rewrites with Claude Opus 4.5 (`ANTHROPIC_API_KEY`) and returns no score, so the 13 December run skipped it. `dslop` is still a prebuilt binary that we did not read.

## Reproduce

Install the other tools in their own environment, then:

```bash
python eval/compare_tools.py score slop-guard eval/results/cmp_slop-guard.csv   # same for defluff
python eval/compare_tools.py report eval/results/cmp_*.csv
```

`slopvac` and `slop-chop` are run as programs; see the header of `eval/compare_tools.py`. The 13 December dev-only pass, with each tool's own flag rule, is `eval/compare_flags.py` (install slop-guard 0.5.0, defluff 0.1.2 and slopvac 2.18.1 in a separate venv; Vale must be on `PATH`).

For the RAID slice, download `raid/partial-train/0000.parquet` from the `refs/convert/parquet` branch of `liamdugan/raid` on Hugging Face (209 MB, MIT), then (about 10 minutes):

```bash
python eval/raid_check.py PATH/0000.parquet
```
