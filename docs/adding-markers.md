# Adding markers

1. Pick the category file in `src/clichefix/data/markers/`.
2. Check the family: if the phenomenon exists, reuse its `family`.
3. Set `evidence` honestly. Without a source use `D` and weight 1-2.
4. Add an example, a `suggestion` and the explanations (or rely on the family text). Run `pytest`.
   Bundled markers are generated: edit `tools/build_dictionary.py` and `tools/suggestions_data.py`, then regenerate (see `tools/README.md`).
   A word with a legitimate technical sense (*robust standard errors*) goes into `data/terms_allowlist.yaml`.
5. Your own dictionary: `clichefix check file.txt --dictionary my_markers/`.
