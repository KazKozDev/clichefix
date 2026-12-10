# Marker format

Each file in `data/markers/` has a `category` and a list of `markers`. Family defaults
(explanations) live in `data/families.yaml`.

| field | required | meaning |
|---|---|---|
| `id` | yes | unique, `<prefix>-<slug>` (`lex`, `phr`, `str`, `fmt`, `ton`, `fic`) |
| `family` | yes | the same phenomenon grouped together; must exist in `families.yaml` |
| `kind` | yes | `word` (inflections matched: -s, -ed, -ing, -ly, y/ies), `phrase`, or `regex` (case-insensitive, multiline) |
| `pattern` | yes | the word, phrase or regular expression |
| `weight` | yes | 1..5 |
| `evidence` | yes | A measured, B vendor data, C editor consensus, D from memory |
| `era` | no | model eras the marker belongs to (`gpt4`, `gpt4o`, `gpt5`, `gpt6`); empty = every era. Used when `analyze(era=...)` is given, see `eras.py` |
| `example` | no | defaults to `pattern`; must be matched by the marker itself (tested) |
| `explanation_en` | no | default to the family text |
| `suggestion` | yes in the bundled dictionary (tested) | a plain replacement (`important`), `(delete)` to cut, or `(rephrase) hint` when no word-for-word swap exists |
| `exclude` | no | legitimate contexts that contain the marker, e.g. `[robust standard errors]`; a hit inside one is ignored. The bundled list is `data/terms_allowlist.yaml` |
| `added` | no | date the marker entered the dictionary |

Rules enforced by tests:
- every marker's family exists and the marker has explanations (own or from the family);
- every marker's example is matched by its own pattern;
- evidence `D` (from memory) caps the weight at 3 until the eval corpus confirms the marker;
- every bundled marker has a `suggestion`, and `(delete)` / `(rephrase)` are the only parenthesised forms;
- every `exclude` / allowlist context contains the marker's word, and allowlist entries name real markers.

Families group one phenomenon recorded in several forms (e.g. all "not X but Y" variants).
Scoring does not dedupe them yet: repeating a device is meant to weigh more, not less.
A repetition detector will handle that (see `detectors/repetition.py`).
