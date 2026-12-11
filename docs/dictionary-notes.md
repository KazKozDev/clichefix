# Dictionary notes

State: 292 markers in 39 families (lexical 96, phrasal 110, format 22, fiction 43,
structural 9, tonal 12). Coverage audit against the klishe catalog (file 01) was done; items
left out on purpose are listed below. Evidence: A 13, B 52, C 80, D 147.
Fiction list: 43 markers, all grade D, weight 1-3; human fiction uses several of them too (*heart skipped a beat*,
*couldn't help but*), so they carry weight 1. In `general` mode the fiction category counts 0.3, in `fiction` 1.5.

Sources: `research/01-katalog-markerov-llm-tekstov.md` (memory, grade D),
`research/07-audit-kataloga-po-dannym.md`, `research/08-novye-markery-iz-issledovanij.md`.

## Left out on purpose
- Too common to mean anything alone: within, across, particularly, potential, findings,
  insights, exhibited, key, challenge, steady, practical, matters (Kobak and Wikipedia lists).
- Normal technical vocabulary: highlight, ecosystem (they flagged human READMEs); also complex, dynamic.
- Removed for being common in human speech: "good question", "good catch", "whisper/echo/hum" as bare words.
- No data or contradicted by data: Oxford comma, parentheses, contractions, perfect grammar,
  generic hedging (may/might/often), even number of list items.
- Whole-text checks, not word lists: rhythm, rule of three, paragraph uniformity, grammar
  (participial clauses, nominalizations), specificity. These belong in `detectors/`.

## Known limits
- Weights are set from the audit, not fitted. See `eval/tune_weights.py` for fitting them on `eval/corpus`.
- Human README files written in Markdown score 27-38 in `general` mode (Markdown markers);
  use `--mode docs` (score 2-13 on the same files).
- `era` is used only when the caller passes an era (`--era`, `analyze(era=...)`, config `era`): markers of other
  eras weigh 0.75 (next era) or 0.5 (further). Factors and era dates (Wikipedia, "not rigid") are tentative.
  Late-2026 entries (`gpt6`) come from a Wikipedia section the page itself marks unreliable.
- The fiction list is mostly grade D.
