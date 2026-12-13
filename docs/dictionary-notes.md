# Dictionary notes

## State

307 markers in 41 families: lexical 96, phrasal 120, format 22, fiction 48, structural 9, tonal 12.
Evidence grades: A 13, B 52, C 95, D 147. Phrasal includes the 10 batch-1 slop-score phrases (`slop.yaml`, weight 2, grade C).

The coverage was checked against the original cliché catalog (`research/01-katalog-markerov-llm-tekstov.md`). What was left out on purpose is listed below. Sources: the three research notes in `research/` ([evidence-base.md](evidence-base.md)).

Fiction: 48 markers, weights 1–3: 43 grade D and 5 grade C. The grade-C five are the batch-1 WritingPrompts keys (`I'd`, `bread`, `hollow`, `the rain`, `bakery`; weight 2 each). Human fiction uses several of them too (*heart skipped a beat*, *couldn't help but*), so they carry weight 1. In `general` mode the fiction category counts 0.3, in `fiction` mode 1.5.

## Left out on purpose

- **Too common to mean anything alone:** within, across, particularly, potential, findings, insights, exhibited, key, challenge, steady, practical, matters (from the Kobak and Wikipedia lists).
- **Normal technical vocabulary:** highlight, ecosystem (they flagged human READMEs), also complex, dynamic.
- **Common in human speech:** "good question", "good catch", "whisper", "echo", "hum" as bare words.
- **No data, or data against:** Oxford comma, parentheses, contractions, perfect grammar, generic hedging (may, might, often), an even number of list items.
- **Whole-text checks, not word lists:** rhythm, lists of three (`str-triads` density in `structure`, plus the whole-sentence `rule3` match in `batch_rules`), paragraph uniformity, grammar (participial clauses, nominalizations), specificity. These live in `detectors/`.

## Known limits

- **Weights: markers are hand-set, one constant is fitted.** Marker weights come from the audit; `eval/tune_weights.py` only proposes changes and the dictionary is never rewritten by a script. Fitted on `eval/corpus` and live in `scoring.py`: `SATURATION` 35 (2026-12-10). Proposed by the same grid but not applied: `SIGNAL_UNIT` 6.0 (code has 3.0) and diversity step 0.0 (code gives 10% per extra category); see `eval/results/tuned_params.json` and `docs/corpus-checks.md` ("Targeted holdout", sensitivity without the shared-chat texts).
- **Markdown README files** written by people score 27–38 in `general` mode (Markdown markers). Use `--mode docs`: the same files score 2–13.
- **Eras** are used only when you pass one (`--era`, `analyze(era=...)`, config `era`). Markers of other eras weigh 0.75 (next era) or 0.5 (further). The factors and the era dates (from Wikipedia, "not rigid") are tentative. The late-2026 entries (`gpt6`) come from a Wikipedia section that the page itself marks as unreliable.
- **The fiction list** is mostly grade D (43 of 48 markers).
