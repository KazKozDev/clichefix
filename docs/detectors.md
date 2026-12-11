# Detectors (whole-text checks)

## In short

Words and phrases are flagged one by one by the dictionary. Detectors look at the text as a whole and report what no single word shows:

| group | what it notices |
|---|---|
| rhythm | sentences or paragraphs that are all about the same length |
| structure | lists of three ("X, Y, and Z"), paragraphs that all open with *Moreover*, one-line punchline paragraphs, the stock essay scheme (intro, First/Second/Third, conclusion), a moral at the end of every paragraph |
| repetition | "not just X, but Y" again and again; the same five-word phrases coming back |
| specificity | almost no numbers or names: the text stays abstract |
| technical | many em dashes, mixed straight and curly quotes, Title Case headings |
| syntax | many comma-led "-ing" clauses (grammar group: the same with spaCy, plus nominalizations and agentless passives) |
| human | plain constructions (*very, perhaps, in order to*) count *against* the score |
| diversity | vocabulary that repeats words *less* than people do |

Each one adds a small weight to the score, or removes some (human). The full rules and thresholds follow.

## Reference

Detectors look at the text as a whole, not at single words. They return either a `Match` (a span
that can be highlighted) or a `Signal` (a measurement with no single location, e.g. even rhythm).
A `Signal` adds `weight * 3` to the weighted density; a negative weight (counter-signal) lowers it.
Detectors see a *prose view* of the text: code, inline code, images, URLs, HTML tags, command lines
and table rows are blanked (offsets unchanged). `technical` works on the raw text.

**All thresholds are tentative.** They were set by reasoning from the audit, then loosened or
tightened after a check on nine human-written READMEs (see "Checked so far"). They must be fitted
on `eval/corpus` before anyone relies on them.

| Module | Signal / match | Rule | Evidence | Min words |
|---|---|---|---|---|
| `rhythm` | `rhy-sentence-length` | coefficient of variation of sentence length < 0.30 (weight 1) or < 0.40 (weight 0.5; halved 2026-12-10, the signal was slightly wrong-way on the corpus); needs 8+ sentences | D | 150 |
| `rhythm` | `rhy-paragraph-length` | CV of paragraph length < 0.25, 5+ paragraphs | D | 150 |
| `structure` | `str-triads` | "X, Y, and Z" lists per 10,000 words: >= 25 (weight 1), >= 40 (weight 2). Pangram: AI ~4x human, but its definition of a triad is unpublished, this regex is looser. Not counted: product and tech names (Linux, macOS, Python 3, PyPI), examples after *such as / including / like*, clause fragments (an item with *is / has / can* or ending in *a / the / to*), *and more / others / etc.* Lowercase tool lists (*pip, pipx, or conda*) still count | B | 150 |
| `structure` | `str-connector-openers` | >= 30% of paragraphs open with Moreover / Furthermore / Additionally / Overall ... (4+ paragraphs) | D | none |
| `structure` | `str-punchline-paragraphs` | >= 25% (and 3+) one-sentence paragraphs of <= 8 words that end with `.` `!` `?` | D | none |
| `structure` | `str-essay-scheme` | the stock essay scheme: the first paragraph announces the topic (*in this article we will explore*, *three key ways*), 3+ body paragraphs open with different ordinals (First, Second, Third, Finally), the last paragraph is a closing (*In conclusion*, *Overall*, *Remember*). All three: weight 2; two with the ordinals: weight 1. 4+ paragraphs | D | none |
| `structure` | `str-paragraph-morals` | among paragraphs of 3+ sentences (4+ of them), the share whose last sentence is a moral (*This shows..., Ultimately..., That's why..., In short..., It's about...*): >= 40% weight 1, >= 60% weight 2 | D | none |
| `structure` | `str-parallel-bullets` | 3+ consecutive list items starting with the same -ing word | D | none |
| `structure` | `det-question-then-answer` (match) | `? Because ...`, `? Simply ...`, `? The answer is ...` | D | none |
| `repetition` | `rep-negative-parallelism` | "not just / not only / it's not / isn't about" 3+ times | D | none |
| `repetition` | `rep-phrases` | 3+ distinct 5-word phrases repeated 3+ times (each with 4+ non-stopwords) | D | 200 |
| `specificity` | `spe-low-concreteness` | numbers + mid-sentence capitalised names < 1.5% of words | D | 200 |
| `technical` | `tec-em-dash-density` | em dashes per 10,000 words: >= 15 (weight 2), >= 30 (weight 3), and at least 3 dashes in total. Pangram: AI 17-45, human 2-5; depends on model and date | B | 150 |
| `technical` | `tec-mixed-quotes` | straight and curly double quotes in one text | C | none |
| `technical` | `tec-title-case-headings` | 3+ Markdown headings, >= 80% in Title Case | C | none |
| `syntax` | `syn-participial-clauses` | comma-led `, -ing` clauses per 1000 words: >= 6 (weight 1), >= 10 (weight 2). Reinhart et al.: 2-5x human; this regex is only a rough proxy | A (phenomenon) | 200 |
| `grammar` (spaCy, optional) | `gra-participial-clauses` | present participial clauses (`advcl`/`acl` with a -ing verb) per 1000 words: >= 8 (weight 1), >= 12 (weight 2). Replaces `syn-participial-clauses` when grammar analysis is on | A (direction), D (threshold) | 200 |
| `grammar` | `gra-nominalizations` | nouns ending -tion/-sion/-ment/-ness/-ity/-ance/-ence/-ism per 1000 words >= 80 (weight 1) | A (direction), D (threshold) | 200 |
| `grammar` | `gra-agentless-passives` | passive subjects with no *by*-agent per 1000 words >= 10 gives weight -1 (models use about half the human rate) | A (direction), D (threshold) | 200 |
| `human` | `hum-plain-constructions` | *very, perhaps, tends to, in order to, the fact that, as a result of, all of the, a part of, one of the best, is the only, was the first* >= 3 per 1000 words gives weight -1 | C | 150 |

## Grammar analysis (optional, spaCy)

`pip install 'clichefix[nlp]' && python -m spacy download en_core_web_sm`, then `--grammar`, config `grammar = true`,
or `analyze(text, grammar=True)` (a model name also works). It is off by default so a score does not depend on whether
spaCy happens to be installed. Reinhart et al. give ratios (2-5x participial clauses, 1.5-2x nominalizations, about
0.5x agentless passives), not cut-offs: the thresholds above are tentative and have not been fitted on the corpus. On human READMEs
participial clauses reached 12 per 1000 words and nominalizations 73, so expect false positives on technical prose.

## Vocabulary richness (`detectors/diversity.py`)
Signal `div-rich-vocabulary` (structural, evidence D, weight 1/2/3 at MATTR-100 of 0.72 / 0.735 / 0.76). MATTR is the moving-average
type-token ratio over 100-word windows; it does not depend on text length the way a plain type-token ratio does. The direction is
the opposite of the first guess: models reuse words *less* than people. On dev (87 human, 133 model texts) the mean is 0.773 for
models and 0.684 for people, AUC 0.90, in every genre and for all five models. With it the dev score AUC went from 0.69 to 0.81.
Limits: thresholds were fitted on dev, and the holdout was seen while the signal was designed, so it is not an independent test
for this signal. Human texts of 250-400 words reach 0.72 in 39% of cases (400-700 words: 6%), so short polished prose can be flagged.

## Not implemented
- Classifier (optional, `detectors/classifier.py`): a ready-made Hugging Face AI-text classifier (default Fakespot RoBERTa-base, Apache-2.0, ~0.5 GB; `--classifier`, `--classifier-model DIR`, `classifier =` in config, `analyze(classifier=...)`). It fills `Report.ai_likelihood` (0..1) and never changes the score, because it is a black box and the score has to stay explainable. Dev corpus (`eval/detector_probe.py`): AUC 0.67 for Fakespot, 0.73 for Desklib (DeBERTa-large, MIT, 1.7 GB, measured only); Claude texts are caught (Desklib 0.85) but GPT-5/6 texts look human to both. Texts under 50 words give no value.
- Perplexity: `perplexity.py` measures how surprising each token is to a local language model (`eval/ppl_probe.py`). It is not part of `analyze` and has no thresholds. Checked on the dev corpus (251 texts), AUC with model texts as positive:
  - GPT-2 small (2019): 0.33, the wrong way round (model texts were *less* predictable than human ones; perplexity 39.8 against 31.6), because a 2019 model does not know 2025-2026 text.
  - Qwen3.5-0.8B-Base (Feb 2026, 1.7 GB, Apache-2.0): perplexity 0.58, spread of surprise 0.62, the right way round but weak (24.3 human against 21.4 model). Claude and DeepSeek texts 0.72, Gemini and Grok 0.57-0.58, GPT texts 0.22 (less predictable than human). By genre: docs 0.69-0.85, social 0.40, business 0.46.
  - Added to the clichefix score (AUC 0.816) it gives at most 0.829, within noise and with the weight chosen on the same texts. Not worth a 1.7 GB model and the slowdown, so it stays out. Run it with `python eval/ppl_probe.py --model DIR` (a model folder; nothing is downloaded). Pangram also calls burstiness and perplexity detectors unreliable.
- Empty attribution (*studies show*, *experts argue*) is handled by dictionary markers, not by a detector.

## Checked so far
- On the repo's own fixtures (written by hand, so circular): the LLM-style essay fires 7 signals,
  the human-style one fires none but the counter-signal.
- On nine human-written READMEs (pip, rich, pytest, ruff, pluggy and others), in `docs` mode:
  - first version of the detectors: scores 25-61, because repeated code lines, tech-term lists and
    short command lines fired `rep-phrases`, `str-triads` and `str-punchline-paragraphs`;
  - after the prose view and stricter thresholds: 0-31; remaining false positives were `str-triads`
    on technical docs (3 of 9 files) and one `rep-phrases`;
  - after the triad filter (names, examples, fragments, *and more*): the 14 raw triad matches in those files
    fell to 5 (one per file), which keeps `str-triads` below its threshold on all nine.
- Corpus results (116 human, 190 model texts, dev/holdout 70/30, `eval/run_eval.py`): score AUC 0.69 on dev without the richness signal, 0.81 with it; era weighting does not improve separation (AUC 0.678-0.680 vs 0.679 without it). Claude and GPT texts remain the hardest (dev mean score 28-29, TPR at 40 about 30%, vs 46-56 and 66% for Gemini/DeepSeek); fiction is the weakest genre.
