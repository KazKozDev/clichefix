# Corpus checks: what we measure, how, and what is still unproven

Everything below runs from `eval/`; the corpus texts themselves are git-ignored (some licences forbid passing them on).
Collection rules: [eval/COLLECTING.md](../eval/COLLECTING.md).

## What is in the corpus (10 December 2026)

| | texts | notes |
|---|---|---|
| human | 160 | all dated before 30 Nov 2022; 119 native, 30 non-native learners, 11 translated; five genres |
| model | 190 | claude 30, gpt 30, grok 30, gemini 50, deepseek 50; 150 `plain`, 20 `no_cliches`, 20 `humanize`; same 30 tasks for every model |
| `edited` (a person rewrites a third of a model text) | 0 | 15 files picked in `eval/edit_me/`, waiting for a person |

Split: 70% `dev`, 30% `holdout`, by a hash of the task or file, so one task never lands on both sides.
Weights, bands and constants are fitted on `dev` only.

## Checks, in the order they are run

1. **Does the score separate the two groups?** `python eval/run_eval.py` — AUC, false positives (human texts at or above
   a threshold) and true positives (model texts), with 95% bootstrap intervals, by genre, model, variant and writer.
   Thresholds are the label edges: 15, 40, 70.
2. **Which markers earn their weight?** `python eval/run_eval.py --markers` — share of human and model texts containing
   each marker, lift, Fisher test; verdicts `confirmed`, `unclear`, `wrong way`, `too few` (fewer than 5 texts).
3. **Can the constants be better?** `python eval/tune_weights.py` — grid over `SATURATION`, `SIGNAL_UNIT`, diversity
   bonus on `dev`; proposes weights, never edits the dictionary.
4. **Are there words we do not know yet?** `python eval/find_markers.py` — words and phrases much more frequent in model
   texts than in human texts. Candidates are mostly task words, so every one needs a person's judgement.
5. **One look at the holdout**, with constants already chosen: `python eval/tune_weights.py --final`.
6. **Does a ready-made classifier agree?** `python eval/detector_probe.py` (measuring tool, not part of the score).
7. **Does the anti-prompt work?** `python eval/antiprompt_probe.py` (10 tasks, one model).
8. **Is the dictionary self-consistent?** `python tools/check_dictionary.py` — exact duplicates and overlapping markers.

Rules that keep the numbers honest: tune on `dev` only; changes that alter the score come before weight tuning;
a marker is raised or removed only when `run_eval.py --markers` supports it on enough texts; every number in the
README comes from a run that can be repeated with the commands above.

## Where the evidence is thin

- **The holdout is no longer independent.** It was read several times while the vocabulary-richness signal was designed
  (`detectors/diversity.py`). Its numbers (AUC 0.745) are reported but should be read as an estimate, not a clean test.
  A clean check needs texts nobody has looked at: new model texts for new tasks, new human texts.
- **218 of 292 markers never appear in the corpus** and 60 more appear fewer than five times. Their weights come from
  published word lists and editor consensus, not from our data. Do not raise or delete them on these counts.
- **One person's writing is missing.** There are no model texts after human editing, which is the commonest real
  use. The score on such texts is unknown until the 15 `edited` files exist.
- **Genres are uneven.** Fiction and docs have the weakest separation; business human texts are speeches and blog posts,
  not emails (false positives 22% on dev).
- **One run per prompt and model.** Model versions: claude = Sonnet 5.5, gpt = ChatGPT Astra 6.2, grok = Expert 4.7,
  gemini = automatic choice (version unknown), deepseek = "V4.1 Flash" by the user's word. Models change; the numbers
  will go stale.
- **Learner and translated texts are few** (30 and 11), so their false-positive rates have wide intervals.

## Two weak spots, looked at marker by marker (11 December 2026)

Run on the main corpus with the dictionary of that day (no change was made afterwards, so these are also the current numbers).

**Writers who are not native speakers.** All 30 learner essays are *social* (Write & Improve), so the comparison is with the
19 native social texts, which had no text at 40 or more. One learner text of 30 reaches 40 (3%; native texts overall 7%,
mean score 19.2 against 15.6). It is flagged for *moreover*, *furthermore* and *in conclusion*, the connectors that essay
courses teach, plus low concreteness. The learners' most frequent markers are the same three connectors (4, 3 and 3 texts
of 30). So the risk is real but small here: a learner who writes a school-style essay can pick up a few points from
connectors that a model also loves. The earlier worry of 17% against 8% does not reproduce on this corpus; the fresh set
has only 2 learner texts (one flagged), which says nothing either way. What we cannot rule out: learners writing in other
genres, and a larger sample. The README says so.

**Fiction.** 33 human and 38 model stories. No human story reaches 40; 2 model stories do (5%), 21 of 38 reach 15.
The marker that fires most in model stories, the unspaced em dash, also fires in human stories: 15 of 33 human against
10 of 38 model texts, so in fiction it does not separate the groups (per 1000 words people use 5.4, Claude and GPT 0,
Gemini 8.8). The named-character markers (*Elara*, *Kaelen*, ...) fire in 4 model stories and in no human story, but are
rare. `find_markers.py --genre fiction` found no new tell: the top candidates on `dev` are plain narrative words (*dark*,
*pulled*, *against the*, *above the*) that come from the prompts and from the human side being 19th-century books, and
none of them repeats on `holdout`. With 15 model stories per split nothing here is strong enough to put in the dictionary,
so the dictionary was left as it is. Use the score on fiction as a weak hint and read the places it marks.

## Open checks

- Robustness: how much the score falls after a model paraphrases the text (plan 2.2.5).
- Per-model markers (`models` field): only if a larger corpus shows different models really have different tells (4.8).
- A fresh holdout (new tasks and texts) before any claim about accuracy is published.
