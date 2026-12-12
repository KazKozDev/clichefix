# JSON output

`clichefix check FILE --json` prints one object; `check FOLDER --json` prints
`{"schema_version", "clichefix_version", "files": [{"file", ...report fields}]}`;
`clichefix diff OLD NEW --json` prints the two scores, `removed`, `added`, `signals_removed`, `signals_added`.

`schema_version` (now `1`) goes up only when an existing field changes meaning or is removed.
New fields do not raise it, so read the fields you need and ignore the rest.

| field | meaning |
|---|---|
| `schema_version`, `clichefix_version` | format version, code version |
| `dictionary_version` | version of the bundled dictionary (`data/VERSION`, a date), separate from the code |
| `score`, `label` | 0..100 and `clean` / `light` / `noticeable` / `strong` |
| `words`, `mode`, `mode_detected` | word count, mode used, whether `auto` chose it |
| `matches[]` | every flagged place: `marker_id`, `category`, `family`, `start`, `end`, `text`, `weight`, `explanation_en`, `suggestion` |
| `signals[]` | whole-text findings with no single place: `id`, `category`, `weight`, `value`, `threshold`, `explanation_en` |
| `category_scores` | weighted hits per 1000 words, per category |
| `contributions` | the same per marker or signal id, biggest first; negative = counts in favour of a human text |
| `density_per_1000` | the density the score is computed from |
| `warnings[]` | for example a text under 150 words |
| `ai_likelihood`, `classifier_model` | only with `--classifier`; not part of the score |
| `predictability`, `predictability_models` | only with `--predictability`; the Binoculars score (low = model-like) and the two models; not part of the score |
| `anti_prompt` | only with `--anti-prompt` |
