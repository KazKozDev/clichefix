# Evaluation

Purpose: measure which markers really separate human and model text, and how often a human text gets a
high score (false positives). Weights and thresholds are tuned here, not by eye.

Texts are git-ignored (`eval/corpus/**/*.txt`); scripts and metadata are in the repository.

| step | command | what it does |
|---|---|---|
| 1 | `python eval/make_prompt_sheet.py` | writes `prompts/PROMPT-SHEET.md`: 250 prompts and the file name for each answer |
| 2 | collect texts | see [COLLECTING.md](COLLECTING.md): model texts in `corpus/llm/`, human texts in `corpus/human/` + `corpus/human_sources.csv` |
| 3 | `python eval/build_meta.py` | checks names, dates, licences; writes `corpus/meta.csv` with a dev/holdout split |
| 4 | `python eval/run_eval.py` | false-positive and true-positive rates with 95% intervals, AUC, by genre, model and variant; `--markers` adds per-marker hit rates |
| 5 | `python eval/tune_weights.py` | fits scoring constants on `dev`, proposes marker weights in `results/` (never edits the dictionary) |
| 6 | `python eval/tune_weights.py --final` | one look at `holdout` with the chosen constants |

Data credits: learner essays are from the Cambridge English Write & Improve corpus (Yannakoudakis, Andersen,
Geranpayeh, Briscoe and Nicholls 2018, *Developing an automated writing placement system for ESL learners*, Applied
Measurement in Education 31:3), student essays from LOCNESS (Centre for English Corpus Linguistics, UCLouvain), both via
the BEA-2019 release. Their licences allow non-commercial research only and forbid passing the texts on: they stay in
the git-ignored `corpus/human/`, and no more than 100 words of any one may be quoted in public.

Files: `evallib.py` (shared code), `prompts/prompts.yaml` and `variants.yaml` (tasks and how they are phrased),
`results/` (outputs, git-ignored).

Rules that keep the numbers honest:
- tune on `dev`; `run_eval.py` shows `dev` unless you pass `--split`; read `holdout` once at the end;
- one prompt never sits in both splits (the split hashes the prompt id);
- human texts must predate 2022-11-30 and carry a licence (checked by `build_meta.py`);
- genre decides the clichefix mode (`evallib.GENRE_MODE`), so reports are per genre;
- the repeat of one fixture in `tests/` is a test of the scripts, not of clichefix.
