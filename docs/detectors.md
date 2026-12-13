# Detectors: checks on the whole text

Words and phrases are flagged one by one by the dictionary. Detectors look at the text as a whole and report what no single word shows.

| group | what it notices |
|---|---|
| rhythm | sentences or paragraphs that are all about the same length |
| structure | lists of three ("X, Y, and Z"); paragraphs that all open with *Moreover*; one-line punchline paragraphs; the stock essay scheme (intro, First/Second/Third, conclusion); a moral at the end of every paragraph |
| repetition | "not just X, but Y" again and again; the same five-word phrases coming back |
| specificity | almost no numbers or names: the text stays abstract |
| technical | many em dashes, mixed straight and curly quotes, Title Case headings |
| syntax | many comma-led "-ing" clauses (with spaCy also nominalizations and agentless passives) |
| human | plain constructions (*very, perhaps, in order to*) count *against* the score |
| diversity | vocabulary that repeats words *less* than people do |
| batch rules | runs of very short sentences; a sentence split by one colon; a corrective pivot ("not X at all but…"); stock announcement, press and closer frames; scene-opener bylines and phrases; a whole sentence that is only a list of three |

Each detector adds a small weight to the score, or removes some (human). Everything below is the reference: rules and thresholds.

## How to read the tables

- A detector returns either a **match** (a span you can highlight) or a **signal** (a measurement with no single place, such as even rhythm). A signal adds `weight * 3` to the density; a negative weight lowers it.
- Detectors see the text without code, inline code, images, URLs, HTML tags, command lines and table rows. `technical` looks at the raw text.
- **Most thresholds are tentative.** They were set by reasoning from the audit, then loosened or tightened after a check on nine human-written READMEs. Where a threshold was fitted or measured on the corpus instead (vocabulary spread, the academic cut), the section says so.
- Evidence grades: A measured, B vendor data, C editor consensus, D from memory.

## Rules

| Module | Signal | Fires when | Grade | Min. words |
|---|---|---|---|---|
| `rhythm` | `rhy-sentence-length` | sentence lengths vary too little: coefficient of variation under 0.30 (weight 1) or 0.40 (weight 0.5). Needs 8+ sentences. The weight was halved on 2026-12-10 because the signal was slightly wrong-way on the corpus | D | 150 |
| `rhythm` | `rhy-paragraph-length` | paragraph lengths vary under 0.25; 5+ paragraphs | D | 150 |
| `structure` | `str-triads` | "X, Y, and Z" lists per 10,000 words: 25 or more (weight 1), 40 or more (weight 2). Not counted: product and tech names (Linux, Python 3), examples after *such as / including / like*, clause fragments, *and more / others / etc.* Lowercase tool lists (*pip, pipx, or conda*) still count. Pangram found AI uses them about 4x more, but does not publish its definition, so this rule is looser | B | 150 |
| `structure` | `str-connector-openers` | 30% or more of paragraphs open with Moreover / Furthermore / Additionally / Overall; 4+ paragraphs | D | none |
| `structure` | `str-punchline-paragraphs` | 25% or more (and 3+) of paragraphs are one sentence of 8 words or fewer ending in `.` `!` `?` | D | none |
| `structure` | `str-essay-scheme` | the first paragraph announces the topic (*in this article we will explore*), 3+ body paragraphs open with different ordinals (First, Second, Third, Finally), the last one is a closing (*In conclusion*, *Overall*). All three: weight 2; two, with the ordinals: weight 1. 4+ paragraphs | D | none |
| `structure` | `str-paragraph-morals` | among paragraphs of 3+ sentences (at least 4 of them), the share whose last sentence is a moral (*This shows…, Ultimately…, That's why…, In short…*): 40% or more weight 1, 60% or more weight 2 | D | none |
| `structure` | `str-parallel-bullets` | 3+ list items in a row start with the same -ing word | D | none |
| `structure` | `det-question-then-answer` (match) | `? Because …`, `? Simply …`, `? The answer is …` | D | none |
| `repetition` | `rep-negative-parallelism` | "not just / not only / it's not / isn't about" 3+ times | D | none |
| `repetition` | `rep-phrases` | 3+ different five-word phrases repeated 3+ times (each with 4+ content words) | D | 200 |
| `specificity` | `spe-low-concreteness` | numbers plus capitalised names mid-sentence make under 1.5% of the words | D | 200 |
| `technical` | `tec-em-dash-density` | em dashes per 10,000 words: 15 or more (weight 2), 30 or more (weight 3), and at least 3 in total. Pangram: AI 17-45, human 2-5; depends on model and date | B | 150 |
| `technical` | `tec-mixed-quotes` | straight and curly double quotes in one text | C | none |
| `technical` | `tec-title-case-headings` | 3+ Markdown headings, 80% or more in Title Case | C | none |
| `syntax` | `syn-participial-clauses` | comma-led `, -ing` clauses per 1000 words: 6 or more (weight 1), 10 or more (weight 2). Reinhart et al. found 2-5x more in LLM text; this rule is a rough proxy | A (phenomenon) | 200 |
| `grammar` (spaCy) | `gra-participial-clauses` | participial clauses per 1000 words: 8 or more (weight 1), 12 or more (weight 2). Replaces `syn-participial-clauses` when grammar analysis is on | A / D | 200 |
| `grammar` | `gra-nominalizations` | nouns ending -tion/-sion/-ment/-ness/-ity/-ance/-ence/-ism: 80 or more per 1000 words (weight 1) | A / D | 200 |
| `grammar` | `gra-agentless-passives` | passives with no *by*-agent: 10 or more per 1000 words gives weight -1 (models use about half the human rate) | A / D | 200 |
| `human` | `hum-plain-constructions` | *very, perhaps, tends to, in order to, the fact that, as a result of, all of the, one of the best, is the only, was the first*: 3 or more per 1000 words gives weight -1 | C | 150 |
| `diversity` | `div-rich-vocabulary` | the word spread (MATTR over 100-word windows) is 0.72 / 0.735 / 0.76 or higher: weight 1 / 2 / 3 | D | none |
| `batch_rules` | `rule-staccato` (match) | at least 8 sentences and at least a fifth of them have 6 words or fewer; weight 1, structural. The highlighted span is the first short sentence | C | none |
| `batch_rules` | `rule-rhetorical_colon` (match) | a sentence with exactly one colon (times such as `3:00` are ignored), 4–18 words before it and 8 or more after, a verb on both sides, and no label (`https://`, `www.`, Figure, Table, Note, Warning, Step) before it; weight 1, structural | C | none |
| `batch_rules` | `rule-corrective_pivot` (match) | "not … at all but …", "n't really … just …" or "didn't …, just …"; weight 3, phrasal. Separate from `rep-negative-parallelism`, which counts repetition over the whole text | C | none |
| `batch_rules` | `rule-stock_frame` (match) | the earliest of: an announcement opening (*This/The study/paper/…* followed within 50 characters by *examined, shows, adds*…), a press line (*today announced*, *for immediate release*, *notes to editors*), or a closer (*now that you…*, *let's get into it*, *feel the difference*, *First up*, *Keywords:*…); weight 3, phrasal. Alone on dev: +8 model, +1 human | C | none |
| `batch_rules` | `rule-scene_opener` (match) | the first sentence opens with a byline ("By …" with a month name within 40 characters), or the text has *the colour of* / *learned the name of*; weight 3, fiction. Alone on dev: +5 model, +0 human | C | none |
| `batch_rules` | `rule3` (match) | a whole sentence that is only "X, Y, and/or Z" (each part 2–40 characters, no commas or full stops inside a part); weight 3, structural. Fires once per matching sentence, unlike the other five rules, which fire at most once. Separate from the `str-triads` density signal. Alone on dev: +5 model, +0 human | C | none |

The six `batch_rules` rows are matches, not signals, so they add weight to the density the way a dictionary hit does, not `weight * 3`. A sentence built by joining lines is not always a substring of the text; a batch match whose snippet cannot be found is dropped rather than pointed at unrelated text.

### Grammar analysis (spaCy, optional)

Install with `pip install 'clichefix[nlp]' && python -m spacy download en_core_web_sm`, then use `--grammar`, `grammar = true` in the config, or `analyze(text, grammar=True)`. It is off by default so a score does not depend on whether spaCy happens to be installed. Reinhart et al. give ratios (2-5x participial clauses, 1.5-2x nominalizations, about 0.5x agentless passives), not cut-offs, so these thresholds are guesses. On human READMEs participial clauses reached 12 per 1000 words and nominalizations 73: expect false alarms on technical prose.

### Vocabulary spread

The first guess was the wrong way round: models reuse words *less* than people, not more. On the dev part (87 human, 133 model texts) the mean is 0.773 for models and 0.684 for people, AUC 0.90, in every genre and for all five models. With this signal the dev score AUC went from 0.69 to 0.81. The thresholds were fitted on dev, and the holdout was seen while the signal was designed, so it is not an independent test. Human texts of 250-400 words reach 0.72 in 39% of cases (400-700 words: 6%), so short polished prose can be flagged.

### Academic mode

Modes are per-category weight multipliers (`data/modes.yaml`, applied in `modes.py`). `academic` uses the same multipliers as `general` (the fiction category counts 0.3), but three things differ (`apply_academic` in `modes.py`):

- the `phr-plays-a-role` marker does not count;
- the participial-clause signal (`syn-participial-clauses`) counts only from 10 per 1,000 words, and the rich-vocabulary signal (`div-rich-vocabulary`) only from a MATTR of 0.735;
- the flag cut is 44 instead of the usual 40 (fiction stays at 29; `noticeable_cut` in `scoring.py`).

`auto` selects academic when the cue rule in `modes.py` reaches 6 points: citations (bracketed references, *et al.*, author–year) at 3 points each, capped at 6; fixed science words at 1 point per 4 words per 1,000, capped at 6; plus 4 points from one companion cue (a section word, two or more hedges, *we* with a method verb, or a number with a unit, percent or p-value) when the science-word rate is at least 10 per 1,000. Academic wins over the other auto labels when it fires.

These settings are the nearest dev row, not confirmed on a sealed set ([corpus-checks.md](corpus-checks.md), "Academic mode"): on targeted academic dev the human flags moved from 12/50 to 6/50 and the model flags from 46/50 to 44/50; on main dev academic texts, 2/23 human and 24/33 model are flagged.

## Outside the score

**Logistic score** (`--score logistic`, or `score = "logistic"` in the config). A frozen batch-1 dot product over the category scores and the named feature contributions: 37 weights, an intercept and a cut, all in `data/logistic.json`. A text flags only when the value is strictly above the cut, 3.039639573142114. The logistic value is printed next to the hand score (`logistic_score`, `logistic_cut` in the report) and does not replace or change it; `--fail-above` still uses the hand score. The command line prints it only when asked. The web page always shows it next to the hand score. On dev, the recorded batch's grouped out-of-fold AUC was 0.9119 against 0.8523 for the hand score with the batch-1 markers; the full-dev fit at the frozen cut flagged 0/119 human and 73/133 model texts ([corpus-checks.md](corpus-checks.md), "Batch 1"). Those are dev numbers for the recorded batch, not a fresh run.

**Classifier** (`--classifier`). A ready-made Hugging Face model for AI text (default Fakespot RoBERTa-base, Apache-2.0, about 0.5 GB; `--classifier-model DIR` for another folder). It fills `ai_likelihood` (0 to 1) and never changes the score, because it is a black box and the score has to stay explainable. On the dev corpus AUC is 0.67 for Fakespot and 0.73 for Desklib (DeBERTa-large, MIT, 1.7 GB, measured only). Claude texts are caught (Desklib 0.85), but GPT-5/6 texts look human to both. Texts under 50 words give no value.

**Predictability** (`--predictability`, or `--predictability-models OBSERVER PERFORMER`). The Binoculars score from two local language models (default Qwen3.5-4B-Base as observer and Qwen3.5-0.8B-Base as performer, from the Hugging Face cache; about 10 GB in memory, so it is slow). It fills `predictability` and `predictability_models` and never changes the score. **Low means the wording is as expected as model text is, high means it holds surprises.** On the corpus AUC is 0.93 on the dev part and 0.89 on the held-back part, the best single number we measured, but it is a black box and was not checked on other kinds of text beyond the corpus; it measures how expected the wording is, not whether the idea is new. Texts under 100 words are skipped with a warning. Needs `clichefix[classifier]`; nothing is downloaded.

**Perplexity** (`eval/perplexity.py`, `eval/ppl_probe.py`). It measures how surprising each token is to a local language model. It is not part of `analyze`. On the dev corpus (251 texts), AUC with model texts as positive:

| model | AUC (perplexity / spread of surprise) |
|---|---|
| GPT-2 small (2019) | 0.33 / n/a: the wrong way round, it does not know 2025-2026 text |
| Qwen3.5-0.8B-Base (Feb 2026, 1.7 GB, Apache-2.0) | 0.58 / 0.62: the right way, but weak |
| Qwen3.5-4B-Base (Apr 2026, 9.3 GB, Apache-2.0, half precision) | 0.75 / 0.76: clearly better |

A bigger model helps a lot. With the 4B model, by LLM: DeepSeek 0.91, Claude 0.87-0.89, Grok 0.82-0.87, Gemini 0.77 / 0.68, but GPT texts **0.29 / 0.42**: GPT texts are *less* predictable than human ones, so for them the signal points the wrong way. By genre: docs 0.83-0.92, fiction 0.79, academic 0.73-0.79, business 0.63-0.71, social 0.62-0.68.

Added to the clichefix score (AUC 0.818 on the same 251 texts), with no fitted weights (the two ranks are simply added): 0.850 with the spread of surprise, 0.841 with perplexity. It helps most where clichefix is weak (Claude 0.68 to 0.85) and hurts on GPT (0.76 to 0.63). On the held-back part (97 texts: 40 human, 57 model) the gain held and was larger: the clichefix score alone 0.739, spread of surprise alone 0.802, the two added 0.839 (perplexity added: 0.786). That part is small, so the interval is wide (roughly plus or minus 0.08). GPT texts stay the weak spot (0.57 combined; 0.36 with perplexity). The choice of the spread of surprise was made after seeing the dev part, and it is also the best on the held-back part, which supports it. It is still not in `analyze`: it needs a 9 GB model and seconds per text. Run it with `python eval/ppl_probe.py --model DIR` (a model folder; nothing is downloaded; loaded in half precision). Pangram also calls burstiness and perplexity detectors unreliable.

**Binoculars, in short:** a way to tell model text from human text by how predictable it is to two language models at once. It is the best single signal we measured: AUC 0.93 on dev and 0.89 on the held-back part, against 0.75 and 0.72 for plain perplexity. Added to the clichefix score it lifts AUC from 0.82 to 0.95 and from 0.74 to 0.90. Texts by GPT stay near chance on the held-back part. It is not in `analyze` (it needs two models in memory); this is a measurement only. The details follow.

**Binoculars** (`eval/perplexity.py`, `python eval/ppl_probe.py --observer DIR --performer DIR`). Hans et al. (ICML 2024) divide the observer's log perplexity of the text by the log cross-perplexity between two close models (how far the second model's guesses are from the first one's). Plain perplexity calls any easy text machine-made; the division takes the text's own difficulty out. Model texts score *lower*. Not part of `analyze`: it needs two models in memory (here 9.3 GB and 1.7 GB) and about 11 seconds per text on this Mac. One pair was tried and nothing was tuned: observer Qwen3.5-4B-Base, performer Qwen3.5-0.8B-Base (same tokenizer, from the local Hugging Face cache). The paper pairs a base model with its instruct version; here the pair differs in size instead, so the numbers are not the paper's setup. Ollama was considered and cannot be used: it returns probabilities only for text it generates, not for a given text, and never the full distribution over the vocabulary that the cross-perplexity needs. AUC, model texts as positive:

| | dev (118 human, 133 model) | held-back (40 human, 57 model) |
|---|---|---|
| Binoculars | **0.930** | **0.889** |
| perplexity (same 4B model) | 0.752 | 0.723 |
| spread of surprise | 0.758 | 0.802 |
| clichefix score alone | 0.818 | 0.739 |
| clichefix + Binoculars (sum of ranks, no fitted weights) | 0.948 | 0.900 |
| clichefix + spread of surprise | 0.856 | 0.852 |

By LLM, Binoculars on dev / held-back: Claude 0.99 / 0.94, DeepSeek 0.99 / 0.96, Gemini 0.97 / 0.95, Grok 1.00 / 0.97, **GPT 0.64 / 0.53**. By genre it is 0.92-0.96 on dev and 0.81-1.00 on the held-back part (fiction is the lowest, 0.81), where perplexity gave 0.63-0.83. So Binoculars is the best single signal measured so far. It is better than perplexity and the spread of surprise in every genre except docs, where the spread is level on dev (0.92) and ahead on the held-back part (0.96 against 0.91). The question was whether the wrong-way result on GPT goes away. On dev it does (perplexity 0.29, Binoculars 0.64), but on the held-back part it does not: 0.53 is chance, with only 9 GPT texts. Added to clichefix, it no longer hurts GPT texts (dev 0.78 against 0.76 alone; held-back 0.59 against 0.59 alone), but it does not help them on the held-back part either. That part is small (the interval is roughly plus or minus 0.08). Not tested: the paper's own pair (base plus instruct), other pairs, texts under 100 words (skipped) and the part of a text beyond 2048 tokens (cut).

**Empty attribution** (*studies show*, *experts argue*) is handled by dictionary markers, not by a detector.

## Checked so far

- On the repo's own fixtures (written by hand, so the check is circular): the LLM-style essay fires 7 signals; the human-style one fires none except the counter-signal.
- On nine human-written READMEs (pip, rich, pytest, ruff, pluggy and others), in `docs` mode:
  - first version: scores 25-61, because repeated code lines, tech-term lists and short command lines fired `rep-phrases`, `str-triads` and `str-punchline-paragraphs`;
  - after the prose view and stricter thresholds: 0-31; the rest were `str-triads` on technical docs (3 of 9 files) and one `rep-phrases`;
  - after the triad filter: the 14 raw triad matches fell to 5 (one per file), below the threshold in all nine.
- On the corpus (116 human, 190 model texts, `eval/run_eval.py`): see [corpus-checks.md](corpus-checks.md). Claude and GPT texts are the hardest (dev mean score 28-29, 30% flagged at 40, against 46-56 and 66% for Gemini and DeepSeek). Fiction is the weakest genre. Era weighting does not improve separation (AUC 0.678-0.680 against 0.679 without it).
