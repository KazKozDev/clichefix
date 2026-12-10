# Architecture

    text ──> context.mask_excluded ──> matcher.find_matches ──┐
         └─> detectors/* (whole-text checks) ─────────────────┼─> scoring ──> Report
                                                              │
    Report ──> report/terminal | report/html | JSON ──> cli (thin wrapper only)

- `dictionary.py` loads and validates `data/markers/*.yaml`.
- `matcher.py` finds markers (word forms for `kind: word`).
- `detectors/` hold checks that need the whole text (rhythm, structure, repetition, specificity,
  technical traces, syntax proxy, human counter-signals); they return `Match` or `Signal`. See
  [detectors.md](detectors.md). Perplexity is still a stub.
- `scoring.py` turns matches into 0..100; formula in [scoring.md](scoring.md).
- `modes.py` applies per-mode weight multipliers.
- `fixer.py` (safe fixes only), `antiprompt.py` (instruction for an LLM).
- `cli.py` only parses arguments, calls `analyze()`, and prints.
