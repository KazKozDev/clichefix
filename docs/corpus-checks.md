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
| Does the score hold when a text is disguised? Homoglyphs, zero-width spaces, extra spaces, case, deleted articles, British spelling, misspellings, shuffled digits (RAID attack list, no model needed) | `python eval/attacks.py` |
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
- **One run per prompt and model.** Versions: claude = Sonnet 5.5 at medium effort (the user's word), gpt = ChatGPT Astra 6.2, grok = Expert 4.7, gemini = automatic choice (version unknown), deepseek = "V4.1 Flash" by the user's word. Models change, so the numbers will go stale.
- **Few learner and translated texts** (30 and 11), so their false-positive rates have wide intervals.

## Two weak spots, checked marker by marker (11 December 2026)

Run on the main corpus with that day's dictionary. Nothing was changed afterwards, so these are also the current numbers.

**Writers who are not native speakers.**

**In short:** learners are not flagged more often than native writers. On these 30 essays they look *more* human to the model-based probes, and their vocabulary is as rich as native writers'. The sample is small, so this is a first look, not proof.

- All 30 learner essays are *social* (Write & Improve), so the comparison is with the 19 native social texts. None of those reaches 40.
- One learner text of 30 reaches 40 (3%; native texts overall 7%). Mean score 19.2 against 15.6.
- It is flagged for *moreover*, *furthermore* and *in conclusion*, the connectors that essay courses teach, plus low concreteness. The learners' most frequent markers are the same three connectors (4, 3 and 3 texts of 30).
- So the risk is real but small: a learner who writes a school-style essay can pick up a few points from connectors that a model also loves.
- An earlier worry of 17% against 8% does not reproduce here. The fresh set has only 2 learner texts (one flagged), which says nothing either way.
- Not ruled out: learners writing in other genres, and a larger sample.
- **Model-based probes** (`python eval/learner_check.py --reference CSV`, with the CSV from `ppl_probe.py`). The cut lets 5% of the native human texts through. Above it: clichefix 3% of learners (1 of 30), perplexity 0%, Binoculars 0%, spread of surprise 7% (2 of 30), top-10 share 3%. Learners have a *higher* perplexity than native social texts (20.1 against 15.0) and a higher Binoculars score (0.83 against 0.77), which reads as less model-like. Liang et al. found the opposite for TOEFL exam essays. These are informal Write & Improve essays full of errors, and errors raise perplexity, so it is not the same test.
- **Vocabulary richness.** The idea was that learners have a poorer vocabulary and so would sit lower on `div-rich-vocabulary`. They do not: mean MATTR is 0.681 against 0.679 for native social texts (0.676 for all native). The marker fires for 2 of 30 learners (7%) and for 4 of 19 native social texts (21%).
- With 0 of 30 flagged, the true rate could still be as high as about 10%. All 30 essays are *social*.

**Fiction.**
- 33 human and 38 model stories. No human story reaches 40. 2 model stories do (5%), and 21 of 38 reach 15.
- The marker that fires most in model stories, the unspaced em dash, also fires in human stories: 15 of 33 human against 10 of 38 model texts. In fiction it does not separate the groups (per 1000 words people use 5.4, Claude and GPT 0, Gemini 8.8).
- The named-character markers (*Elara*, *Kaelen*, ...) fire in 4 model stories and in no human story, but they are rare.
- `find_markers.py --genre fiction` found no new tell. The top candidates on `dev` are plain narrative words (*dark*, *pulled*, *against the*, *above the*) that come from the prompts and from the human side being 19th-century books. None repeats on `holdout`.
- With 15 model stories per split, nothing is strong enough for the dictionary, so it was left as it is. Use the score on fiction as a weak hint and read the places it marks.

## Disguised text (character attacks)

**In short:** swapping letters for look-alikes from another alphabet used to hide a text from clichefix, and now it does not. Case, spelling, misspellings and deleted articles change little. Double spaces still hide a few phrases.

`python eval/attacks.py` applies the RAID attacks that need no model (Dugan et al., ACL 2024; see [evidence-base.md](evidence-base.md)) to all 350 texts, with a fixed seed, and scores them again. The subtle attacks touch only a small share of the text, as in RAID. Run on 12 December 2026, threshold 40.

| attack | model texts, mean score | change | human texts, mean score | model texts at 40+ | human texts at 40+ |
|---|---|---|---|---|---|
| none | 40.1 | +0.0 | 15.8 | 47% | 6% |
| homoglyph, 1 in 5 look-alike letters | 81.5 | +41.3 | 77.7 | 81% | 79% |
| homoglyph, every e | 82.9 | +42.8 | 79.1 | 81% | 79% |
| zero-width space in 1 in 5 words | 83.4 | +43.3 | 81.3 | 81% | 79% |
| extra spaces after 1 in 5 spaces | 36.8 | -3.3 | 12.8 | 40% | 4% |
| case swapped in 1 in 10 words | 39.2 | -0.9 | 14.9 | 44% | 4% |
| articles deleted | 43.9 | +3.7 | 19.1 | 53% | 11% |
| British spelling | 40.0 | -0.1 | 15.6 | 47% | 6% |
| misspelling in 1 in 10 words | 40.6 | +0.5 | 16.6 | 48% | 6% |
| digits shuffled | 40.1 | +0.0 | 15.8 | 47% | 6% |

- **Homoglyphs used to hide the dictionary.** Before the fix (`homoglyphs.py`), swapping 1 in 5 look-alike letters lowered the share of model texts at 40+ from 47% to 36%, and swapping every Latin `e` for the Cyrillic one lowered it to 21% (mean score 22.1). Now the markers are found again.
- **Why the score goes up, for human texts too.** A word that mixes alphabets is reported as a finding (`det-homoglyph`, weight 1), and such an attack makes hundreds of them, so the score reaches about 80 whoever wrote the text. That is a flag on the disguise, not on the style. Zero-width spaces behave the same way through the existing invisible-character marker. One stray look-alike letter in a 500-word text adds about 6 points (8 to 14 on a test text). `disable=["det-homoglyph"]` turns the finding off and leaves the score where the original text had it.
- **Not caught.** A word made only of look-alikes (a lone Cyrillic `а`). The web page (`engine.js`) does not fold look-alikes yet.
- **Extra spaces cost a little.** Phrase markers expect exactly one space, so double spaces hide some of them (-3.3 points, 47% to 40% at 40+). Listed in `TODO.md` 11.1.
- **The other attacks do not matter.** Case, deleted articles, British spelling, misspellings and shuffled digits move the model-text mean by less than 4 points.
- Paraphrase and synonym swaps (model attacks) now have their own run: see "Paraphrased by a model" below.

## Paraphrased by a model

**In short:** asking a model to paraphrase its own text does not hide it from clichefix — scores go up, not down (mean 39.5 to 59.5, flagged 28 to 46 of 60, none fell below the cut-off). Every backend that answered behaved the same way. This matches the earlier "elevate the language" probe: rewriting adds stock phrasing instead of removing it.

`python eval/paraphrase_attack.py` paraphrases 60 main-dev model texts (stratified by genre and model, seed 7) through the local OpenAI-compatible router at temperature 0.7 and scores originals and paraphrases in each text's own genre mode; flags are noticeable or worse at the mode-correct cut-off (29 for fiction, 40 otherwise). Run on 13 December 2026. The router exposes only an `auto` route (forcing a model id errors with "no available candidates"), so backends could not be chosen in advance; the exact provider and model behind each answer were recorded from the response, and paraphrases are cached under `eval/results/paraphrase_cache/` (git-ignored) so reruns make no new calls.

| paraphraser | n | mean before → after | median change | flagged before → after | fell below |
|---|---|---|---|---|---|
| all backends | 60 | 39.5 → 59.5 | +15.5 | 28 → 46 | 0 |
| groq gpt-oss-120b | 16 | 38.8 → 71.4 | +31.0 | 8 → 13 | 0 |
| mistral codestral | 13 | 33.6 → 54.7 | +16.0 | 4 → 9 | 0 |
| local qwen3.6 (brief said avoid; kept, same direction) | 13 | 48.3 → 56.3 | +0.0 | 7 → 10 | 0 |
| mistral ministral-14b | 10 | 34.8 → 55.9 | +17.0 | 4 → 8 | 0 |
| mistral ministral-8b | 4 | 41.2 → 53.2 | +9.5 | 2 → 2 | 0 |
| four singletons (nemotron-ultra, muse-spark, muse-ember, nemotron-vl) | 4 | mixed | mixed | 3 → 4 | 0 |

Rule-based attacks on the same 60 texts, for comparison: homoglyph-every-e 85.7 mean, 50 flagged, 0 fell below; extra spaces 36.2 mean, 23 flagged, 5 fell below; British spelling 39.4 mean, 28 flagged, 0 fell below (full table is the script output).

- **Nothing fell below the cut-off.** No paraphrase, from any backend, moved a flagged text under it.
- **The rise is the finding.** Paraphrased texts read more templated to the scorer, not less; the per-backend rows agree, including the local model the brief excluded.

## Asking a model to polish the text (Liang et al.)

**In short:** when a model is asked to "elevate the language" of its own text, the probes that rest on perplexity lose it (flagged: 15% of texts before, 0% after), but clichefix flags it **more**, not less (25% before, 85% after), because the polished text is full of stock literary words and long dashes. Binoculars held up best (70% before, 60% after). Twenty texts and one small model: a first look, not a verdict.

`python eval/elevate_check.py generate` and `score` (see the header of the script). 20 model texts, spread over the five models and the genres (some are the `no_cliches` and `humanize` variants), were rewritten by a local 4B model (Ollama, `qwen3:4b-instruct-2507`) with the prompt of Liang et al., "Elevate the provided text by employing literary language", plus "keep the meaning, the facts and the length". The cut lets 5% of 158 human texts through.

| statistic | cut | flagged before | flagged after | mean before | mean after |
|---|---|---|---|---|---|
| clichefix score | 42 | 25% | 85% | 33.6 | 73.5 |
| vocabulary richness (MATTR) | 0.755 | 50% | 60% | 0.759 | 0.769 |
| perplexity | 7.47 | 15% | 0% | 11.7 | 16.6 |
| spread of surprise | 2.44 | 20% | 0% | 2.59 | 2.87 |
| Binoculars | 0.688 | 70% | 60% | 0.642 | 0.690 |

- **Why clichefix goes up.** The "literary" rewrite is exactly the style the dictionary knows: the long dash without spaces appears in 19 of 20 polished texts (4 of 20 before), and so do *journey* (7 texts), *navigate*, *weave*, *labyrinth*, *enduring*, *unspoken*, *symphony* and *tapestry*. The texts also grew by 24% on average although the prompt asked to keep the length.
- **Why the perplexity probes go down.** Rarer words make the text less predictable, so perplexity rises (11.7 to 16.6) and the text no longer looks model-made to a probe that only measures predictability. This is the effect Liang et al. describe. Binoculars divides it out, and it fell the least.
- **Limits.** One small local model and a prompt that asks for literary language, which pulls in clichés; a stronger model or a different prompt may do better. Twenty texts, so every share moves by 5 points per text. Liang et al.'s drop from 100% to 13% was for GPT detectors on essays and is not reproduced here.
- **Not done:** the other direction of Liang et al. (making native text look non-native), and a larger sample.

## Tells named by expert readers (Russell et al.)

**In short:** the paper's experts also pointed to three tells that are not in our dictionary: the names *Emily* and *Sarah*, titles like *Dr.* and *Prof.*, and quotations always placed the same way. On our corpus none of them shows up in model texts, so none was added. The paper's main clue groups (words, sentence shape, grammar) are already covered; the fourth, originality, is the one real gap, and a rule-based tool cannot judge it well.

`python eval/expert_signs.py` (non-fiction only, 127 human and 152 model texts):

| group | texts | Emily or Sarah | a title | 2+ paragraphs ending in a quote |
|---|---|---|---|---|
| human | 127 | 0 | 1 (1%) | 14 (11%) |
| all models | 152 | 1 (1%) | 0 | 2 (1%) |

- **The names.** One model text of 152 has one of them, no human text does. The paper found them in 63 to 70% of the non-fiction articles that GPT-4o and Claude 3.5 Sonnet wrote. Our tasks are other kinds of text (an email, an abstract, a README, a blog post), so the names do not come up. A signal would almost never fire here.
- **Titles.** One human text and no model text. The paper saw the excess mostly after "humanizing" a text; we do not have that case.
- **Quotes in the same place.** The direction is the opposite one: human texts have two or more paragraphs ending in a quotation more often (11%) than model texts (1%), so it would flag people. It was built as a simple count, not as the paper's "same format everywhere", so this is a weak test of the idea.
- Not measured on fiction as a signal; with fiction included the picture is the same (names 0% and 1%, quotes 19% human and 12% model).

How the paper's clue groups map to what clichefix has (the paper's share is the part of the experts' explanations that named the group):

| paper's clue group | share | what clichefix has | gap |
|---|---|---|---|
| vocabulary | 53.1% | 218 dictionary markers (96 lexical, 110 phrasal, 12 tonal), including the paper's examples *delve* and *crucial*; vocabulary richness (`div-rich-vocabulary`) | none |
| sentence structure | 35.9% | rule of three (`str-triads`), sentence and paragraph rhythm, repeated phrases, "not X but Y", question-then-answer, 9 structural markers | covered, but weaker than vocabulary |
| grammar | 24.8% | participial clauses, nominalizations, agentless passives (`--grammar`) | needs spaCy and is off by default |
| originality | 23.7% | only a rough proxy: few numbers and names (`spe-low-concreteness`) | not covered: no check for generic ideas or the lack of a view |

## Texts with no ideas of their own (originality)

**In short:** we tried to catch "generic text, no thoughts of its own" with seven simple counts. None of them separates model texts from human ones the way the idea predicts. On our corpus models are about as concrete as people, and they use fewer vague words, not more. The one rough proxy we already had (few numbers and names) is weak and works only in academic and fiction texts. So rules alone do not detect missing ideas; the closest thing that works is predictability (Binoculars, [detectors.md](detectors.md)), which is not in the package. No new signal was added.

`python eval/originality_probe.py --by-genre --by-model`. AUC with model texts as the positive class (0.5 = no difference; below 0.5 the model texts have *less* of it):

| feature (per 100 words) | AUC dev | AUC held-back | mean, human | mean, model |
|---|---|---|---|---|
| numbers | 0.54 | 0.41 | 1.63 | 1.30 |
| names (capitalised, mid-sentence) | 0.47 | 0.48 | 4.44 | 3.87 |
| dates, percentages, money, units | 0.58 | 0.44 | 0.38 | 0.35 |
| vague words (*various*, *factors*, *aspects*, ...) | 0.37 | 0.37 | 0.89 | 0.51 |
| hedges (*may*, *often*, *typically*, ...) | 0.47 | 0.47 | 0.41 | 0.32 |
| first person | 0.39 | 0.58 | 2.18 | 1.63 |
| sentences that restate an earlier one | 0.45 | 0.46 | 1% | 0% |

- **Nothing points the expected way on both parts.** Dates and numbers look slightly useful on dev (0.58, 0.54) and flip below 0.5 on the held-back part. First person flips the other way. Vague words are the only steady one, and they say the opposite of the idea: people use more of them than models do (0.37 on both parts, in every model but Claude).
- **The existing proxy** (`spe-low-concreteness`, texts of 200+ words) fires for 24% of human and 28% of model texts. Its AUC is 0.53 on dev and 0.62 on the held-back part. By genre it works in academic texts (0.78; 13% of human against 42% of model texts) and fiction (0.68), is near chance in business and docs, and points the wrong way in social texts (0.41; 53% of human against 45% of model texts). It stays at its small weight; it should not be read as an originality check.
- **Why this is hard.** The models in the corpus were asked for concrete things (an email, an abstract, a README), and they put in numbers and names. Missing ideas show up as a lack of a point of view or of a surprising example, which counting words cannot see.
- **What we did with it:** predictability (Binoculars) is the closest stand-in for originality. It separates the groups well (AUC 0.93 and 0.89) but it measures how expected the wording is, not whether the idea is new. It is now an optional extra that never changes the score, like the classifier's `ai_likelihood`: `--predictability` ([detectors.md](detectors.md)).

## Closeness to a typical model answer (originality, second try)

**In short:** since counting words cannot see missing ideas, we tried a different way: ask a local model to write the task a text could have answered, let it answer that task twice, and measure how close the text is in meaning to those answers. Model texts are closer to the typical answer than human texts are, and the effect holds on both parts of the corpus (AUC 0.68 and 0.75). It is weaker than Binoculars (0.93 and 0.89) but it is a different kind of information: it hardly overlaps with the clichefix score (correlation 0.21), and the two together reach 0.77 and 0.80 against 0.76 and 0.73 for clichefix alone. It works well for business texts (0.92) and not at all for academic ones (0.51). Nothing was added to the package; it needs a generating model, which is too heavy for a linter.

`python eval/typical_answer_probe.py generate ...` then `score` (160 raw texts, 40 per label and split; `qwen3:4b-instruct` writes the task and two answers of about the text's length, `multilingual-e5-small` measures similarity; model texts are the raw `plain` variant only). Same method for human and model texts, because the corpus has no human text written for the same task.

| number | AUC dev | AUC held-back | mean, human | mean, model |
|---|---|---|---|---|
| similarity to the answers | 0.68 | 0.75 | 0.87 | 0.90 |
| best match | 0.67 | 0.77 | 0.88 | 0.90 |
| task gain (minus similarity to answers of the same genre) | 0.55 | 0.65 | 0.05 | 0.06 |

By genre (similarity, all 160 texts): business 0.92, fiction 0.81, social 0.79, docs 0.68, academic 0.51.

- **What it shows.** Texts of assistants stay closer to what a model would say on the topic, in both topic and wording. That is the nearest thing to "an idea a model would have had anyway" that we could measure.
- **What it does not show.** Part of it may be style, not ideas: a model's wording is close to a model's wording. The "task gain" column removes what is common to a whole genre, and its AUC drops to 0.55 and 0.65, so a good part of the signal is genre and style.
- **Caveats.** 80 human and 80 model texts, so the difference between 0.68 and 0.75 is within noise; the reference answers come from one small model, and the task is guessed from the text itself, so a human text whose task was not typical gets a poor reference.
- **Combination.** clichefix with the similarity, by sum of ranks without fitted weights: AUC 0.77 on dev and 0.80 on the held-back part (clichefix alone 0.76 and 0.73). The gain is not large and rests on 160 texts.

## A second fresh set, read once (2026-12-12)

**In short:** we built a new set that was never used to pick any weight or threshold and read it once. Overall clichefix separates model texts from human ones well (AUC 0.83), and in scientific introductions very well (0.96), but with two problems at the usual threshold of 40. In academic texts it flags 36% of human introductions (10 of 28), and in fiction it catches none of the model texts (0 of 24) although it ranks them correctly (AUC 0.91). So the order is good and the cut-off is wrong for these genres. Nothing was changed because of this set; a change would make it no longer independent.

What is in it (`eval/corpus_fresh_2/`; the texts are git-ignored, the tables are tracked):

- **Human, 58 texts:** 28 introductions of PLOS ONE research articles (CC BY, published before 2022-11-30) and 30 excerpts of 10 public-domain novels (Project Gutenberg). `eval/build_fresh_human.py` builds them.
- **Model, 49 texts:** 10 new tasks (`eval/prompts/prompts_fresh_2.yaml`: 5 introductions of articles, 5 fiction scenes) sent to GPT, Claude, Grok, Gemini and DeepSeek, one new chat per task, plain variant, answers saved unedited. One text is missing (DeepSeek, task fic-25). Versions: Claude Sonnet 5.5 at medium effort; GPT, Grok and DeepSeek assumed to be as in the main corpus, not confirmed; Gemini auto. A first try of GPT in one chat for all ten tasks was thrown away because the texts could have influenced each other, and two Grok answers that lost their spaces were left out.

`python eval/run_eval.py --corpus eval/corpus_fresh_2`:

| | human | model | AUC | human flagged at 40 | model caught at 40 |
|---|---|---|---|---|---|
| all | 58 | 49 | 0.83 | 17% (9-28%) | 49% (35-61%) |
| academic | 28 | 25 | 0.96 | 36% | 96% |
| fiction | 30 | 24 | 0.91 | 0% | 0% |

By model, share caught at 40: Claude 40%, DeepSeek 56%, Gemini 50%, GPT 50%, Grok 50%. The brackets are 95% bootstrap intervals; with 107 texts they are wide.

- **Academic false alarms.** The human texts that score highest carry *furthermore*, *valuable*, *plays a role*, *pivotal*, *paramount*. These are common in the introductions of scientific articles, and this is a different part of the article from the main corpus (excerpts of the article body, 6% flagged), so the two rates are not comparable one to one. It is still a real weakness for the case where someone checks an introduction.
- **Fiction.** Model fiction scores 20 on average against 6.7 for human fiction. Both are far below 40, so the usual threshold never fires; a lower cut-off for the fiction mode would be needed. We did not choose one on this set.
- **Headings.** 12 of 25 model introductions begin with a heading such as `**Introduction**` (3 of 30 in the main corpus), the human excerpts have none. Removing the heading before scoring leaves the academic AUC at 0.961 and the catch rate at 24 of 25, so the result does not depend on it.
- **Size.** 10 tasks, two genres, one text missing. It says where to look, not how accurate the tool is.
- **Coverage gaps (from `meta.csv`).** Only academic and fiction genres — no business, docs or social texts. One DeepSeek fiction text missing (`fic-25`), so 24 model fiction texts against 30 human ones. Only Claude's version is confirmed (Sonnet 5.5 at medium effort); GPT, Grok and DeepSeek versions are not confirmed for this set, and Gemini's is unknown (`auto`).

## Targeted holdout, read once (2026-12-13)

**In short:** we checked the two frozen choices on a held-back set built for the same two weak spots. The fiction cutoff of 29 holds: it flags none of 40 human excerpts and catches more model scenes (3 of 30) than the usual 40 (0 of 30). Academic stays as it was: no fix passed on dev, so nothing was added, and the holdout flags 10 of 40 human introductions at the usual threshold.

What is in it (`eval/corpus_targeted_dev/` = tuning, `eval/corpus_targeted_holdout/` = this check; texts git-ignored, metadata tracked):

- **Human, 80 holdout texts (100 dev):** 40 PLOS introductions (CC BY, published before 2022-11-30) and 40 Project Gutenberg excerpts (1900-1930 novels plus 1950s-1960s unrenewed magazine stories, US public domain). Built by `eval/build_targeted_human.py`.
- **Model, 60 holdout texts (100 dev):** 6 introductions and 6 scenes per model (`aca-41`..`aca-46`, `fic-41`..`fic-46`), one new chat per prompt except where noted below, answers saved unedited. Versions as recorded in `gen-log.csv`: GPT-6.2 (Thinking effort High), Claude Sonnet 5.5 Medium, Grok Auto (version not shown), Gemini Авто (version not shown), DeepSeek (toggles only; 13 answers pasted by hand, see limitation).
- **Frozen choice (from dev, `reports/targeted-dev-choice.md`):** academic multiplier 1 with cutoff 40 (no candidate passed: even removing all five suspect markers left 6 of 50 human introductions flagged); fiction cutoff 29 (targeted dev 2/50 human = 4%, 5/50 model = 10%; no new main-dev human flags). Fiction AUC on this set's dev part is 0.72 (main corpus fiction: 0.91), so the fiction signal itself is weak here and the cutoff only shifts a weak ranking.

`python eval/targeted_check.py --holdout --academic-factor 1 --fiction-cut 29` (single run, parameters frozen on dev):

| | human | model | AUC | human flagged | model caught |
|---|---|---|---|---|---|
| academic, cutoff 40 | 40 | 30 | .9308 | 25% (10/40) | 100% (30/30) |
| fiction, cutoff 40 | 40 | 30 | .6871 | 0% (0/40) | 0% (0/30) |
| fiction, cutoff 29 | 40 | 30 | .6871 | 0% (0/40) | 10% (3/30) |

- **Academic verdict:** nothing was added (no fix passed on dev). At the unchanged cutoff, holdout flags 10 of 40 human introductions, close to the 12 of 50 on dev.
- **Fiction verdict:** cutoff 29 holds. Human flags are 0 of 40 (rule: at most 5%), and model catches are 3 of 30, above the 0 of 30 at cutoff 40. The cutoff changes no ranking (same AUC either way); most model scenes still score below 29.
- **Shared chats (limitation).** 13 hand-pasted DeepSeek answers came from chats with 2-3 prompts each instead of one new chat per prompt: `deepseek__aca-46__plain.txt` (with fic-31), `deepseek__fic-31` through `deepseek__fic-40` (paired 32/33, 34/35, 36/37, 38/39; fic-40 shares its chat with holdout fic-41/42), `deepseek__fic-41__plain.txt` and `deepseek__fic-42__plain.txt` (with fic-40). Answers in one chat may have influenced each other, and the fic-40 chat crosses the dev/holdout line, so the two splits are not fully independent for these files.
- **Sensitivity (not a new choice).** Same frozen parameters with those 13 files excluded, using the script's own functions on the filtered rows: dev fiction at 29 flags 2/50 human and 5/40 model (AUC .7470); holdout fiction at 29 flags 0/40 human and 3/28 model (AUC .6915); academic unchanged on both parts (dev 12/50 and 46/50, holdout 10/40 and 29/29). The verdict is the same without them.

## Separation by text length (2026-12-13)

**In short:** length does not explain the score away. On the main dev set the middle bin (300-450 words, 33 human and 103 model texts) separates with AUC 0.80, close to the overall 0.82, and the targeted holdout middle bin reaches 0.82 with no human flags. Long human texts flag more often than short ones, so length and genre stay confounded.

`python eval/auc_by_length.py` (report only, chooses nothing). Bins use the scored word count; flagged means noticeable or worse at the mode-correct cut-off (29 for fiction, 40 otherwise). Bins with fewer than 20 texts on either side are marked SMALL and prove nothing alone.

| set | bin | human | model | AUC | human flagged | model flagged |
|---|---|---|---|---|---|---|
| main dev | <300 | 47 | 11 | .927 SMALL | 2% | 73% |
| main dev | 300-450 | 33 | 103 | .800 | 12% | 51% |
| main dev | >450 | 39 | 19 | .711 SMALL | 5% | 37% |
| main holdout | <300 | 11 | 4 | .784 SMALL | 9% | 75% |
| main holdout | 300-450 | 14 | 45 | .817 SMALL | 7% | 44% |
| main holdout | >450 | 16 | 8 | .656 SMALL | 0% | 0% |
| targeted dev | 300-450 | 49 | 75 | .831 | 6% | 49% |
| targeted dev | >450 | 51 | 25 | .703 | 22% | 56% |
| targeted holdout | 300-450 | 36 | 45 | .820 | 0% | 53% |
| targeted holdout | >450 | 44 | 14 | .739 SMALL | 23% | 64% |

The targeted sets have no texts under 300 words by construction (200-word floor), and one model text under 300 on targeted holdout. On the targeted sets the long bin flags more human texts (22-23%) than the middle bin (0-6%): longer PLOS introductions carry more academic markers, so the length split cannot separate length from genre here. Most main-corpus bins are SMALL; only the main dev middle bin is large on both sides.

## Academic fix attempt with Kobak excess words (2026-12-13)

**In short:** we tried down-weighting ordinary scientific words using Kobak's pre-2022 PubMed baselines. No pre-specified rule met the target on academic dev: the best leaves 8 of 50 human introductions flagged, above the 10% cap. Nothing was added, and the blind confirmation set `eval/corpus_targeted_holdout2/` stays unread.

Data: Kobak et al. 2024 excess-vocabulary counts (Kobak repo, MIT licence), pooled 2019–2021 PubMed abstracts against 2024, cached git-ignored at `eval/results/cache_targeted/kobak-llm-excess-vocab/`. Of the five suspect words, pivotal (2024 rate 3.16× the earlier rate) and valuable (2.46×) are excess style words; furthermore (6.5% of earlier abstracts) and paramount (0.20%) are common but not excess; "plays a role" is not a unigram in the table and moves only when a variant discounts phrasal matches.

Target (fixed before the run): at most 5/50 human and at least 43/50 model flags at 40 on targeted academic dev; on main dev all genres, at most 7/119 human and at least 68/133 model flags with AUC at or over 0.819580. Non-fiction flags at 40, fiction at the existing 29. The first listed variant passing everything would have been frozen; none was.

| Variant | Targeted academic (hum / mod / AUC) | Main, all genres (hum / mod / AUC) | Gate |
|---|---|---|---|
| baseline | 12/50 / 46/50 / .942400 | 7/119 / 68/133 / .819580 | human 24% |
| half | 11/50 / 46/50 / .945200 | 7/119 / 68/133 / .822771 | human 22% |
| zero | 8/50 / 45/50 / .944800 | 7/119 / 68/133 / .825235 | human 16% |
| boost | 13/50 / 45/50 / .927600 | 8/119 / 69/133 / .823277 | human 26%; main human 8 |
| density-1 | 9/50 / 42/50 / .942200 | 7/119 / 63/133 / .819233 | human 18%; model 42/50; main model 63; AUC down |
| one-half | 13/50 / 45/50 / .927600 | 8/119 / 68/133 / .822613 | human 26%; main human 8 |
| two-half | 13/50 / 45/50 / .927600 | 8/119 / 65/133 / .820054 | human 26%; main human 8; main model 65 |
| two-zero | 13/50 / 45/50 / .927600 | 8/119 / 62/133 / .804827 | human 26%; main human 8; main model 62; AUC down |

**Verdict: none passes.** Doubling the excess style words raises human flags, because PLOS introductions already use them. Zeroing the common non-excess words is the only change that holds the main split while cutting academic flags, and it stops at 8/50. Re-run 2026-12-13 via `python eval/academic_kobak.py` reproduces these exact numbers.

Next step: a diagnosis of what else drives human science scores is running; the confirmation, if any rule ever passes, would read `eval/corpus_targeted_holdout2/` once.

## Era weighting on the main corpus (2026-12-13)

**In short:** scoring every text with era `gpt5` instead of no era changes almost nothing: dev AUC moves from .8196 to .8213 with one fewer model text flagged (67 vs 68 of 133), holdout AUC from .7452 to .7463 with identical flags. Per genre the shifts are equally small in both directions. Era weighting does not improve separation.

`python eval/era_check.py` scores main-corpus dev (119 human, 133 model) and holdout (41 human, 57 model) with `era=None` and `era="gpt5"` (the value in `run_eval --help`). Flags are noticeable or worse at the mode-correct cut-off (29 for fiction, 40 otherwise); `gpt5` is one fixed choice for all texts, nothing was picked per text or fitted. Run on 13 December 2026.

| split | era | human flagged | model flagged | AUC | mean human / model |
|---|---|---|---|---|---|
| dev | off | 7/119 | 68/133 | .8196 | 15.7 / 41.7 |
| dev | gpt5 | 7/119 | 67/133 | .8213 | 15.5 / 41.4 |
| holdout | off | 2/41 | 23/57 | .7452 | 15.9 / 36.5 |
| holdout | gpt5 | 2/41 | 23/57 | .7463 | 15.6 / 36.4 |

By genre, dev off → gpt5 AUC: academic .9236 → .9223 (model 25/33 → 24/33, human 2/23 both), business .8079 → .8113, docs .8230 → .8276, fiction .7843 → .7783 (flags 0/25 and 2/23 both), social .8761 → .8766. Holdout flags are identical with and without the era in every genre (academic 0/8 and 4/5, business 2/5 and 7/14, docs 0/9 and 2/9, fiction 0/8 and 2/15, social 0/11 and 8/14); AUC moves are at the third decimal. Small bins (8-16 texts) should not be read alone.

## Diversity bonus step on the main corpus (2026-12-13)

**In short:** rescoring dev and holdout with the tuner's step of 0.0 instead of the live 0.1 raises AUC slightly and lowers human flags on both splits, but catches fewer model texts (8 fewer on dev, 4 fewer on holdout). Nothing was changed: the live constant stays 0.1 until a decision weighs the missed models against the fewer false alarms.

`python eval/diversity_check.py` replays every main-corpus report through the live formula (only the step varies), flagging noticeable or worse at the mode-correct cut-off (29 for fiction, 40 elsewhere). Dev is printed at 0.0, 0.05 and 0.1. Holdout is printed at 0.1 only. The decision stays 0.1; holdout does not choose. The table is the 13 December measurement, including the holdout 0.0 and 0.05 rows from that earlier sweep.

| split | step | human flagged | model flagged | AUC | mean human / model |
|---|---|---|---|---|---|
| dev | 0.0 | 5/119 | 60/133 | .8242 | 14.4 / 38.6 |
| dev | 0.05 | 6/119 | 64/133 | .8224 | 15.1 / 40.2 |
| dev | 0.1 | 7/119 | 68/133 | .8196 | 15.7 / 41.7 |
| holdout | 0.0 | 1/41 | 19/57 | .7490 | 14.6 / 33.7 |
| holdout | 0.05 | 2/41 | 19/57 | .7490 | 15.1 / 35.2 |
| holdout | 0.1 | 2/41 | 23/57 | .7452 | 15.9 / 36.5 |

The gate passes on both splits (AUC up, human flags down), so the rule as written does not reject 0.0 — but the price is missed models, and the AUC gaps are a few thousandths. The call to change `scoring.py` is not made here.

## Academic attempts without and with a detector (2026-12-13)

**In short:** two academic trials on dev missed a cap of 5 human flags out of 50. The structural rescore (participial clauses only from 10 per 1,000 words, richness only from MATTR 0.735, and dropping "plays a role"), including every combination and zeroing furthermore and paramount, still flagged 6 of 50 human introductions. Model flags stayed at 46 of 50. A separate academic cut from 41 to 70, alone or with those three rules, still flagged 12 of 50, because the library mode detector has no academic label: called without the filename, it marked all 50 human and all 50 model PLOS introductions as general. Main dev academic rows stayed at 2 of 23 human flags and 25 of 33 model flags.

A later rule-based detector (citations, a fixed science-word list, numbers with a unit or a p-value, "we" plus a method verb, section words, and hedges; academic at 6 points) labels 50 of 50 human and 45 of 50 model PLOS introductions as academic, and 2 non-academic main-dev texts (one business, one social). Main-dev academic texts are labeled 13 of 23 and 17 of 33. Routed through that detector, no cut from 41 to 70, alone or with the three structural rules, holds human flags to 5 of 50 and model flags to 44 of 50. The nearest rows are a cut of 44 with those rules (6 of 50 human, 44 of 50 model) and a cut of 46 with those rules (5 of 50 human, 41 of 50 model). Nothing is frozen, and the blind holdout was not read.

## Batch 1 (2026-12-13)

**In short:** the frozen batch is now in the tool. Added: 10 slop-score phrases and 5 WritingPrompts keys (I'd, bread, hollow, the rain, bakery), each weight 2 and grade C, plus staccato (weight 1), a rhetorical colon (weight 1) and a corrective pivot (weight 3). Left out of the freeze: rule3, "first time", the scene opener and the stock frame. "first time" stays out. The 0-100 hand score and the cuts (fiction 29, otherwise 40) stay the default. `clichefix check --score logistic` (or `score = "logistic"`) prints the frozen dot product. It flags only when the value is above 3.039639573142114. It is off by default on the command line. The web page always shows it next to the hand score.

Dev numbers below are the recorded batch, not a new run. Hand score plus the 18 markers, cuts 29/40: main 7/119 human, 83/133 model, AUC 0.8523 (academic 2/23 and 26/33, AUC 0.9269; business 4/18 and 19/24, AUC 0.8137; docs 0/15 and 12/29, AUC 0.8368; fiction 0/25 and 12/23, AUC 0.8652; social 1/38 and 14/24, AUC 0.8788). wp fiction 2/80 and 81/149, AUC 0.8705. Targeted 15/100 and 68/100, AUC 0.8128 (academic 12/50 and 46/50, AUC 0.9458; fiction 3/50 and 22/50, AUC 0.8178).

Logistic choice number: grouped out-of-fold AUC 0.9119, a gain of 0.0596 over 0.8523. Strict out-of-fold cut: 3/119 humans and 66/133 models. Full-dev fit at the frozen cut: main 0/119 and 73/133, AUC 0.9616 (academic 0/23 and 18/33, AUC 0.9822; business 0/18 and 13/24, AUC 0.9757; docs 0/15 and 11/29, AUC 0.8667; fiction 0/25 and 16/23, AUC 0.9539; social 0/38 and 15/24, AUC 0.9857). wp fiction 2/80 and 34/149, AUC 0.7729. Targeted 2/100 and 44/100, AUC 0.8992 (academic 2/50 and 33/50, AUC 0.9578; fiction 0/50 and 11/50, AUC 0.8556).

Stage-1, each sealed set opened once under the old pass rule, not remeasured here. Fiction (`corpus_wp_holdout`): shipped 2/40 human and 18/80 model; with markers 5/40 and 49/80. Academic (`corpus_targeted_holdout2`): shipped 15/40 and 38/40; logistic 4/40 and 30/40. On fiction, hand and logistic both failed that rule (hand 5 humans against a shipped 2; logistic AUC 0.8133, short of the margin; logistic humans were 0/40 and models 19/80). On academic, hand matched the shipped 15 humans and passed; logistic AUC 0.9391 was short of the margin. Business, docs and social were not in either set.

- `rule-stock_frame` (weight 3, phrasal): alone on dev +8 model and +1 human. Restored by decision, not by a pass rule.
- `rule-scene_opener` (weight 3, fiction): alone on dev +5 model and +0 human. Restored by decision, not by a pass rule.
- `rule3` (weight 3, structural; kept apart from `str-triads`): alone on dev +5 model and +0 human. Restored by decision, not by a pass rule.

## Academic mode (2026-12-13)

**In short:** academic is a mode in the tool. Auto selects it when the measured cue rule reaches 6 points. The flag cut is 44. Participial clauses count only from 10 per 1,000 words, rich vocabulary only from MATTR 0.735, and `phr-plays-a-role` does not count. On targeted academic dev the study moved human flags from 12/50 to 6/50 and model flags from 46/50 to 44/50. One run of this library on those same dev files, with the batch-1 markers already in the scorer, got 6/50 human and 45/50 model. Main dev, with academic settings only on texts the detector calls academic: docs, fiction and social match genre mode on this library (0/15 and 11/29, 0/25 and 14/23, 1/38 and 14/24). Business humans go from 4/18 to 3/18. Main academic is 2/23 human and 24/33 model. This was not confirmed on a sealed set. The cut and the three rules were not retuned.

## Combined verdict (2026-12-13)

**In short:** On the 252 main-dev texts the three flags do not land together on a human text. All three flag 0 of 119 humans and 53 of 133 model texts. Two of the three flag 0 humans and 41 model texts. One flag is up for 15 humans and 31 model texts. None are up for 104 humans and 8 model texts. With only the hand score and the logistic score, both flag 0 of 119 and 58 of 133, one flags 8 of 119 and 49 of 133, and neither flags 111 of 119 and 26 of 133. The wrong kind of text in a level, rounded to the nearest percent with a 95% Wilson range: all three, 0% (between 0% and 7%); two of three, 0% (between 0% and 9%); one of three, 33% (between 21% and 47%); none of the three, 7% (between 4% and 13%). Hand and logistic only: both, 0% (between 0% and 6%); one, 14% (between 7% and 25%); neither, 19% (between 13% and 26%). These rates come from our test set, where humans and model texts are about half and half, so on real text with a different mix the error rate will differ. Measured on the texts these scores were tuned on; on new texts expect more mistakes. On the public RAID slice the logistic score was near chance (AUC 0.52), so the levels' error rates above hold only for text like ours. This is not proof of who wrote it.

Counted once on main dev. No sealed set was opened and nothing was retuned. On a model-leaning level the error is the human texts there divided by every text there. On "no clear signs" the error is the model texts there divided by every text there. The percentage is that share rounded to the nearest percent. The range is a 95% Wilson interval with z = 1.96. A text is academic when the cue rule fires, and otherwise uses its genre mode. The hand score flags at that mode's cut (fiction 29, academic 44, otherwise 40): 7 of 119 humans and 96 of 133 model texts. The logistic score flags only above 3.039639573142114: 1 of 119 and 69 of 133. Binoculars is the cached dev number and flags at or under 0.71, the cut that keeps 7 of 119 humans: 7 of 119 and 107 of 133. Every cache row matched the text.

| Hand flag | Logistic flag | Binoculars flag | Human texts | Model texts |
|---|---|---|---|---|
| no | no | no | 104 | 8 |
| no | no | yes | 7 | 18 |
| no | yes | no | 1 | 7 |
| no | yes | yes | 0 | 4 |
| yes | no | no | 7 | 6 |
| yes | no | yes | 0 | 32 |
| yes | yes | no | 0 | 5 |
| yes | yes | yes | 0 | 53 |

## Open checks

- Robustness: how much the score falls after a model paraphrases the text.
- Per-model markers (the `models` field): only if a larger corpus shows that different models really have different tells.
- A larger fresh holdout with all five genres. The second fresh set (above) covers academic and fiction only, with 10 tasks.
