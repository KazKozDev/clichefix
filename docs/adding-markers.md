# Adding markers

## Add one marker

1. Pick the category file in `src/clichefix/data/markers/`.
2. If the phenomenon already has a family, reuse it (`family`).
3. Set `evidence` honestly. With no source, use `D` and weight 1-2.
4. Add an example, a `suggestion` and the explanations (or rely on the family text), then run `pytest`.
5. A word with a legitimate technical sense (*robust standard errors*) goes into `data/terms_allowlist.yaml`.

The bundled markers are generated: edit `tools/build_dictionary.py` and `tools/suggestions_data.py`, then regenerate (see `tools/README.md`). The fields are in [marker-schema.md](marker-schema.md).

To try your own words without touching the bundled dictionary, put them in your own folder: `clichefix check file.txt --dictionary my_markers/`.

## When a new model comes out

Models change their habits within months, so the dictionary is dated (`dictionary_version` in the JSON report; the file is `src/clichefix/data/VERSION`). A refresh is a normal release step. Keep this order, so the numbers stay honest.

1. **Collect.** Get texts from the new model for the tasks in `eval/prompts/`, one new chat per prompt (see `eval/COLLECTING.md`). Save them in `eval/corpus/llm/` as `<model>__<prompt>__plain.txt`, write the exact model version and date in `meta.csv`, then run `python eval/build_meta.py`.
2. **Find candidates.** `python eval/find_markers.py --model <model> --split dev --csv candidates.csv`. It lists words and phrases the model uses in more documents than people do, and only those that appear under several prompts, so topic words drop out. These are candidates, not findings.
3. **Confirm.** Run it again with `--split holdout`. Keep only candidates that show up on both parts. Throw out anything normal in one genre (*robust* in statistics, *landscape* in geography).
4. **Add.** Follow the steps above. A marker without an outside source gets evidence `D` and weight 1-2. Evidence `C` needs the frequency ratio from step 3 written in its explanation. Set `era` to the model generation the habit belongs to (tags and dates in `src/clichefix/eras.py`; a new generation needs a new tag there). Regenerate the YAML, rebuild the web page (`clichefix export-web clichefix.html`) and run `pytest`; it includes the check that the web page and Python agree.
5. **Measure again.** `python eval/run_eval.py`. The score must not get worse on human texts: look at false alarms at threshold 40, especially for learners and fiction. Do not run `tune_weights.py --final` for a routine refresh; weights of new markers stay low.
6. **Bump** `src/clichefix/data/VERSION` to today's date and add a line to `CHANGELOG.md`.

The fresh set is single-use. `eval/corpus_fresh/` was read once on 2026-12-11 and is no longer independent: once the dictionary is updated after seeing it, it is not a fair test. Build a new one before you quote a held-out number again (`eval/prompts/prompts_fresh.yaml` shows how: new tasks, new human sources).

There is no `clichefix suggest-markers` command on purpose. Finding candidates needs human texts of the same genres next to the model texts. Users usually have only the model side, and one-sided counts show topic words, not habits. So this step stays in `eval/` as a maintainer tool.
