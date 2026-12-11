# Architecture

```text
text ──> context.mask_excluded ──> matcher.find_matches ──┐
     └─> detectors/* (whole-text checks) ─────────────────┼─> scoring ──> Report
                                                          │
Report ──> report/terminal | report/html | JSON ──> cli (thin wrapper only)
```

| module | what it does |
|---|---|
| `dictionary.py` | loads and checks `data/markers/*.yaml` |
| `matcher.py` | finds markers (word forms for `kind: word`) |
| `detectors/` | checks that need the whole text: rhythm, structure, repetition, specificity, technical traces, syntax proxy, human counter-signals. They return a `Match` or a `Signal` ([detectors.md](detectors.md)) |
| `scoring.py` | turns matches into a 0–100 score ([scoring.md](scoring.md)) |
| `modes.py` | per-mode weight multipliers |
| `fixer.py` | safe fixes only |
| `antiprompt.py` | the "do not use these words" list for an LLM |
| `cli.py` | only parses arguments, calls `analyze()` and prints |

Perplexity is not part of `analyze`: it is a measuring tool for the evaluation (see [detectors.md](detectors.md)).
