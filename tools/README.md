# tools

`build_dictionary.py` generates `src/clichefix/data/families.yaml` and `src/clichefix/data/markers/*.yaml`.
`suggestions_data.py` holds the replacement hint for each marker id (`id -> text`).

The generated YAML is overwritten on every run, so edit these two files, not the YAML:

    python tools/build_dictionary.py src/clichefix/data
    pytest

`data/terms_allowlist.yaml`, `data/modes.yaml` and `data/schema.json` are written by hand and are not touched.
