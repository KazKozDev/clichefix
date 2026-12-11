# Corpus checks: what we measure, and what is still unproven

Everything here runs from `eval/`. The texts themselves are git-ignored, because some licences forbid passing them on. Collection rules: [eval/COLLECTING.md](../eval/COLLECTING.md).

## What is in the corpus (10 December 2026)

| | texts | notes |
|---|---|---|
| human | 160 | all dated before 30 Nov 2022; 119 native, 30 non-native learners, 11 translated; five genres |
| model | 190 | claude 30, gpt 30, grok 30, gemini 50, deepseek 50; 150 `plain`, 20 `no_cliches`, 20 `humanize`; the same 30 tasks for every model |
| `edited` (a person rewrites a third of a model text) | 0 | 15 files are picked in `eval/edit_me/`, waiting for a person |

The split is 70% `dev` and 30% `holdout`, by a hash of the task or file, so one task never lands on both sides. Weights, bands and constants are fitted on `dev` only.

## What the score means in numbers

Numbers for the part used to tune the tool (119 human texts, 133 model texts), model texts counted as the positive class.

![Share of human and model texts flagged at score 15, 40 and 70, with 95% intervals](img/scores.jpg)

- **A low score proves nothing.** Nearly half of human texts score 15 or more.
- **A high score is worth a look, not an accusation.** Only 6% of human texts score 40 or more.
- **Some LLMs are caught far better than others.** 66% of DeepSeek and Gemini texts score 40 or more, but only 29–38% of Claude, GPT and Grok texts. Texts written with "avoid clichés" in the prompt still reach 40 half the time.
- **The test is not clean.** AUC is 0.82 on the tuning part (0.5 is a coin flip, 1 is perfect). On a held-back part it was 0.75, but we had seen that part while building the tool, so treat it as an estimate.
- **Fiction is the hardest type of text.** Strongest on academic and social writing (AUC 0.92 and 0.88), weakest on fiction (0.78).
- **Non-native writers** were not flagged more often (4% against 7% at score 40), but that rests on 23 essays.

## The checks

| question | command |
|---|---|
| Does the score separate the two groups? AUC, false positives (human texts at or above a threshold), true positives (model texts), with 95% bootstrap intervals, by genre, model, variant and writer. Thresholds are the label edges: 15, 40, 70 | `python eval/run_eval.py` |
| Which markers earn their weight? Share of human and model texts with each marker, lift, Fisher test. Verdicts: `confirmed`, `unclear`, `wrong way`, `too few` (under 5 texts) | `python eval/run_eval.py --markers` |
| Can the constants be better? A grid over `SATURATION`, `SIGNAL_UNIT` and the diversity bonus on `dev`. Proposes weights, never edits the dictionary | `python eval/tune_weights.py` |
| Are there words we do not know yet? Words much more frequent in model texts. Mostly task words, so each needs a person's judgement | `python eval/find_markers.py` |
| One look at the holdout, with constants already chosen | `python eval/tune_weights.py --final` |
| Does a ready-made classifier agree? (a measuring tool, not part of the score) | `python eval/detector_probe.py` |
| Does the anti-prompt work? (10 tasks, one model) | `python eval/antiprompt_probe.py` |
| Is the dictionary consistent? Exact duplicates and overlapping markers | `python tools/check_dictionary.py` |

Rules that keep the numbers honest:
- Tune on `dev` only.
- Changes that alter the score come before weight tuning.
- A marker is raised or removed only when `run_eval.py --markers` supports it on enough texts.
- Every number in the README comes from a run that can be repeated with the commands above.

## Where the evidence is thin

- **The holdout is no longer independent.** It was read several times while the vocabulary-richness signal was designed (`detectors/diversity.py`). Its AUC of 0.745 is an estimate, not a clean test. A clean test needs texts nobody has looked at: new model texts for new tasks, new human texts.
- **Most markers have no data.** 218 of 292 never appear in the corpus and 60 more appear fewer than five times. Their weights come from published word lists and editor consensus. Do not raise or delete them on these counts.
- **Texts edited by a person are missing**, which is the commonest real use. The score on them is unknown until the 15 `edited` files exist.
- **Genres are uneven.** Fiction and docs separate worst. The human business texts are speeches and blog posts, not emails (false positives 22% on dev).
- **One run per prompt and model.** Versions: claude = Sonnet 5.5, gpt = ChatGPT Astra 6.2, grok = Expert 4.7, gemini = automatic choice (version unknown), deepseek = "V4.1 Flash" by the user's word. Models change, so the numbers will go stale.
- **Few learner and translated texts** (30 and 11), so their false-positive rates have wide intervals.

## Two weak spots, checked marker by marker (11 December 2026)

Run on the main corpus with that day's dictionary. Nothing was changed afterwards, so these are also the current numbers.

**Writers who are not native speakers.**
- All 30 learner essays are *social* (Write & Improve), so the comparison is with the 19 native social texts. None of those reaches 40.
- One learner text of 30 reaches 40 (3%; native texts overall 7%). Mean score 19.2 against 15.6.
- It is flagged for *moreover*, *furthermore* and *in conclusion*, the connectors that essay courses teach, plus low concreteness. The learners' most frequent markers are the same three connectors (4, 3 and 3 texts of 30).
- So the risk is real but small: a learner who writes a school-style essay can pick up a few points from connectors that a model also loves.
- An earlier worry of 17% against 8% does not reproduce here. The fresh set has only 2 learner texts (one flagged), which says nothing either way.
- Not ruled out: learners writing in other genres, and a larger sample.

**Fiction.**
- 33 human and 38 model stories. No human story reaches 40. 2 model stories do (5%), and 21 of 38 reach 15.
- The marker that fires most in model stories, the unspaced em dash, also fires in human stories: 15 of 33 human against 10 of 38 model texts. In fiction it does not separate the groups (per 1000 words people use 5.4, Claude and GPT 0, Gemini 8.8).
- The named-character markers (*Elara*, *Kaelen*, ...) fire in 4 model stories and in no human story, but they are rare.
- `find_markers.py --genre fiction` found no new tell. The top candidates on `dev` are plain narrative words (*dark*, *pulled*, *against the*, *above the*) that come from the prompts and from the human side being 19th-century books. None repeats on `holdout`.
- With 15 model stories per split, nothing is strong enough for the dictionary, so it was left as it is. Use the score on fiction as a weak hint and read the places it marks.

## Open checks

- Robustness: how much the score falls after a model paraphrases the text.
- Per-model markers (the `models` field): only if a larger corpus shows that different models really have different tells.
- A fresh holdout (new tasks and texts) before any claim about accuracy is published.
