# How to collect the corpus

Goal: texts the evaluation can trust. Both sides must look alike in length, genre and topic, or the
score will measure the difference in genre, not in who wrote it. Add the texts to `eval/corpus/`, then run
`python eval/build_meta.py` (writes `meta.csv`, checks everything) and `python eval/run_eval.py`.

Texts are git-ignored (`eval/corpus/**/*.txt`); only the scripts and metadata are in the repository.
Plain `.txt`, UTF-8, one text per file, 200-800 words. Do not clean the text: keep its Markdown, quotes and dashes.

## Model texts: `corpus/llm/<model>__<prompt_id>__<variant>.txt`

1. Run `python eval/make_prompt_sheet.py`. It writes `eval/prompts/PROMPT-SHEET.md`: one block per task and variant.
2. In a **new chat** for every prompt (no history, no system prompt, default settings), paste the prompt
   and save the answer as one file. Strip nothing except the model's own chat remarks before and after the text
   only if the task is plainly separate from them. Leaving chat leftovers is fine and informative: note it in `meta.csv`.
3. Name: `gpt__biz-01__plain.txt`, `claude__fic-03__humanize.txt`. Model names: `gpt`, `claude`, `grok`, `gemini`,
   `deepseek` (add others freely). Put the exact model version and the date in `meta.csv` (`version`, `date`).

Phases, so you can stop early and still have something useful:

| phase | what | files |
|---|---|---|
| A | 2 models, `plain`, all 30 tasks | 60 |
| B | the other 3 models, `plain`, all 30 tasks | 90 |
| C | all 5 models, `no_cliches` and `humanize`, 10 core tasks | 100 |
| D | `edited` versions of plain texts, by hand (`python eval/make_edit_batch.py` picks 15) | 15 |

## Human texts: `corpus/human/<genre>__<slug>.txt`

Genres: `business`, `academic`, `fiction`, `social`, `docs`. Aim for 20 per genre (100 total), roughly matching the
model tasks in length and subject. Rules:

- **Written before 30 November 2022** (ChatGPT's release). Check the date of the text itself, not of the website.
- **Licence you may use.** Record it. Suitable sources: public-domain books (Project Gutenberg) for fiction,
  US government publications for business and academic, arXiv abstracts from before 2022 for academic,
  older README files from permissively licensed repositories for docs, a published email dataset such as Enron's
  for business, CC-licensed blogs and forum archives from before 2022 for social.
- Include **messy and non-native** writing, not only polished prose; otherwise false positives will be underestimated.
- Cut to a stretch of 200-800 words that stands alone.

Provenance goes into `corpus/human_sources.csv` (`file,date,source,license,notes,writer`). `writer` is `native`
(default), `learner` (non-native) or `translated`; `run_eval.py` reports the false-positive rate for each.
`python eval/extract_extra_human.py` adds learner essays (Write & Improve), student essays (LOCNESS) and
translated prose (Gutenberg) from files you downloaded; the first two licences allow non-commercial research only
and forbid passing the texts on, so they stay local. `build_meta.py` refuses
human files that are missing from it or are dated 2022-11-30 or later.

## Fresh set

`eval/corpus_fresh/` follows the same rules with new tasks (`prompts/prompts_fresh.yaml`) and new human sources (different
PLOS articles, Fed speeches, Gutenberg books, StackExchange posts, GitHub READMEs, none of them in `corpus/`). Model
answers were saved from the chat as shown (Markdown rebuilt from the page, chat intro lines kept). It is run once and
not used for tuning; see `eval/README.md`.

## Splits

`build_meta.py` assigns each prompt (all its models and variants) or human file to `dev` (70%) or `holdout` (30%)
by a hash, so the same task never lands on both sides. Tune weights on `dev` only; read `holdout` once at the end
(`tune_weights.py --final`).
