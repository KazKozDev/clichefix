# Vale style

`clichefix export-vale DIR` writes the dictionary as a [Vale](https://vale.sh) style, for documentation teams that already
run Vale in CI or in their editor and do not want a second tool.

```bash
clichefix export-vale styles            # creates styles/Clichefix/ with one rule per marker
```

`.vale.ini`:

```ini
StylesPath = styles
MinAlertLevel = suggestion
[*.md]
BasedOnStyles = Clichefix
```

- One `existence` rule per marker, so each hit carries its own reason and suggestion. Weight 3 and above is a `warning`,
  lighter markers are `suggestion`. `--min-weight 3` keeps only the strongest rules. `--name` changes the style name.
- Markdown formatting markers (bold in running text, emoji headings, and similar) are checked against the raw text.
- Regenerate after you update clichefix; the folder is rebuilt from scratch, so do not edit the generated files. Put your
  own exceptions in `.vale.ini` (`Clichefix.lex-robust = NO`) or in a separate style.

What you do **not** get compared with `clichefix check`:

- The 0-100 score, the per-category scores, modes and eras, and the whole-text detectors (sentence rhythm, vocabulary
  spread, paragraph shape). Vale reports one hit at a time.
- Two markers that need look-behind (`fmt-title-case-line`, `lex-additionally-initial`); Go regular expressions have none.
  The export prints them.
- The context exclusions of 17 markers ("robust standard errors" is fine). Those rules carry a comment and will over-flag.

Checked against Vale 3.30.0 on the 350-text eval corpus (as `.txt`, rules generated with default options): 759 of
clichefix's 776 hits are also Vale hits. The 17 it misses are the two markers above. Vale reports 323 more, nearly all
`fmt-code-fence-open`, because Vale reads a code fence in a `.txt` file as text; in `.md` files it skips code.
`tests/test_export_vale.py` runs Vale when it is installed (`VALE_BIN=/path/to/vale pytest`).
