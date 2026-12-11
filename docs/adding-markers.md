# Adding markers

1. Pick the category file in `src/clichefix/data/markers/`.
2. Check the family: if the phenomenon exists, reuse its `family`.
3. Set `evidence` honestly. Without a source use `D` and weight 1-2.
4. Add an example, a `suggestion` and the explanations (or rely on the family text). Run `pytest`.
   Bundled markers are generated: edit `tools/build_dictionary.py` and `tools/suggestions_data.py`, then regenerate (see `tools/README.md`).
   A word with a legitimate technical sense (*robust standard errors*) goes into `data/terms_allowlist.yaml`.
5. Your own dictionary: `clichefix check file.txt --dictionary my_markers/`.

## Updating the dictionary when a new model comes out

Models change their habits within months. The dictionary is dated (`dictionary_version` in the JSON report; the file is
`src/clichefix/data/VERSION`), so a refresh is a normal release step. The order below keeps the numbers honest.

1. **Collect.** Get texts from the new model for the tasks in `eval/prompts/`, one new chat per prompt
   (see `eval/COLLECTING.md`, model texts). Save them in `eval/corpus/llm/` as `<model>__<prompt>__plain.txt`,
   write the exact model version and date in `meta.csv`, then `python eval/build_meta.py`.
2. **Look for candidates.** `python eval/find_markers.py --model <model> --split dev --csv candidates.csv`.
   It lists words and phrases the model uses in more documents than people do, and requires them to appear under several
   different prompts, so topic words drop out. Read the list as candidates, not findings.
3. **Confirm.** Run the same command with `--split holdout`; keep only candidates that show up on both splits.
   Throw out anything that is a normal word in one genre (*robust* in statistics, *landscape* in geography).
4. **Add.** Follow the steps above. A new marker without an outside source gets evidence `D` and weight 1-2;
   `C` needs the frequency ratio from step 3 written in the marker's explanation. Set `era` to the generation the habit belongs to
   (tags in `src/clichefix/eras.py`; a new generation needs a new tag and start date there). Regenerate the YAML, rebuild the web page
   (`clichefix export-web clichefix.html`) and run `pytest` (it includes the web/Python parity check).
5. **Re-measure on the main corpus.** `python eval/run_eval.py`. The score must not get worse on human texts: look at
   the false-positive rate at threshold 40, especially for learners and fiction. Do not run `tune_weights.py --final`
   for a routine refresh; weights of new markers stay low.
6. **Bump** `src/clichefix/data/VERSION` to today's date and add a line to `CHANGELOG.md`.

**The fresh set is single-use.** `eval/corpus_fresh/` was read once on 2026-12-11 and is not independent any more: once
the dictionary has been updated after seeing it (or the markers were chosen with its failures in mind), it stops being a
fair test. Build a new one (`eval/prompts/prompts_fresh.yaml` shows how: new tasks, new human sources) before you quote
a held-out number again.

**Why there is no `clichefix suggest-markers` command.** Finding candidates needs a corpus of human texts of the same genres
next to the model texts. A user usually has only the model side, and one-sided counts surface topic words, not habits. So the
step stays in `eval/` as a maintainer tool. If you only want to try your own words, write them in your own dictionary
(`--dictionary my_markers/`) and check them with `clichefix check`.
