# Changelog

## 0.1.0 (unreleased)
- Project skeleton: dictionary, matcher, scoring, CLI.
- Term exclusions: `exclude` field and `data/terms_allowlist.yaml` ("robust standard errors" is not flagged).
- A `suggestion` for every marker (replacement, `(delete)` or `(rephrase)`).
- Block quotes are skipped by default (`skip_quotes`); `clichefix: ignore` and `ignore-next` line comments.
- Project config `.clichefix.toml` / `[tool.clichefix]`; CLI flags `--config`, `--no-config`.
- Score: repeat penalty for the same marker (3rd hit onwards, up to 2x).
- Em-dash detector needs at least 3 dashes.
- Evaluation pipeline in `eval/`: prompts and variants, prompt sheet, `build_meta.py`, `run_eval.py`
  (rates, AUC, bootstrap intervals, per-marker table), `tune_weights.py` (scoring constants, weight proposals).
- `scoring.DIVERSITY_STEP` is now a named constant.
- New `str-paragraph-morals` signal: most paragraphs end in a summing-up sentence.
- `--mode auto` / `mode = "auto"` / `analyze(mode="auto")` guesses docs, business, fiction, social or general from surface cues; `Report.mode` and `mode_detected` say what was used.
- Fiction dictionary: 19 → 43 markers (all grade D); dictionary is 284 markers.
- `str-triads` no longer counts product names, examples after *such as*, clause fragments or *and more*; new `str-essay-scheme` signal (announce, First/Second/Third, closing).
- Removed `fmt-curly-quotes` and `fmt-heading-in-prose` (more common in human texts on the dev corpus: 54% vs 32%, 17% vs 7%); `rhy-sentence-length` weights halved. Dictionary is 282 markers. Dev AUC 0.571 → 0.674, mean human score 43.5 → 22.9.
- 3 structural and 7 tonal markers (conclusion heading, *The bottom line:*, *I apologize for the confusion*, *thrilled to announce*, ...); dictionary is 292 markers. Word forms accept British double l (*unravelled*).
- `detectors/perplexity.py` and `eval/ppl_probe.py`: token-surprise measurement with a local model; no thresholds and not part of the score (GPT-2 small gave the opposite direction on the corpus).
- `clichefix check FOLDER` (recursive, table by file) and `clichefix diff OLD NEW` (what left, what appeared, score change).
- `--html FILE`: self-contained HTML report with every flagged place highlighted and a tooltip (reason and replacement) on each.
- `--fix` / `--diff` (`fixer.py`: invisible characters, no-break spaces, `utm_*` URL parameters; code is skipped, idempotent; dashes and curly quotes deliberately left alone) and `--anti-prompt` (`antiprompt.py`: an LLM instruction banning the clichés found, plus one rule per structural or formatting habit; `build_general()` gives a text-free block).
- `eval/antiprompt_probe.py` and `eval/antiprompt_test/`: DeepSeek texts written with the anti-prompt, 10 tasks. Score 57 -> 34, classifier probability 0.78 -> 0.57, vocabulary richness unchanged.
- New whole-text signal `div-rich-vocabulary` (`detectors/diversity.py`, vocabulary richness by MATTR-100; dev AUC 0.69 -> 0.81). `SATURATION` 25 -> 35 (fewer false positives, same separation). `fiction` mode multipliers refitted (ordinary categories 0.5, format 0). Weights of `fmt-spaced-em-dash`, `fmt-title-case-line`, `lex-prioritize` raised to 2.
- Optional AI-text classifier: `--classifier` / `--classifier-model DIR` / `classifier =` / `analyze(classifier=...)`, `Report.ai_likelihood`, extra `clichefix[classifier]`. Off by default, not part of the score, no downloads.
- `eval/detector_probe.py`: runs ready-made Hugging Face AI-text classifiers (Desklib, Fakespot) on the corpus; measuring tool only.
- Optional grammar analysis with spaCy (`--grammar`, `grammar = true`, extra `clichefix[nlp]`): participial clauses, nominalizations, agentless passives.
- Era weighting: `analyze(era=...)`, `--era`, config `era`; unknown era labels in a dictionary are rejected.
- `--categories LIST` and `--min-weight W` (also `analyze(categories=, min_weight=)`): keep only some categories or only strong hits; the score is computed from what is kept.
- Terminal report: "share of score" per category and a table of the biggest contributing markers/signals (`Report.contributions`).
- JSON: `schema_version`, `clichefix_version`, `dictionary_version` (`data/VERSION`, a date), `contributions`, `warnings`; folder `--json` is now an object with a `files` list. Documented in `docs/json-output.md`.
- Texts under 150 words get a warning (terminal, HTML, JSON); empty input and a bare terminal stdin give a clear message and exit code 2.
- English only: removed `explanation_ru` (markers, families, detectors, schema) and the `--lang-explain` flag. The 13 markers that had a specific Russian note now carry it in English. `tools/build_dictionary.py` regenerates the same dictionary.
- README repositioned: clean up LLM-assisted drafts; the score is not proof of authorship.
- Eval corpus: 44 more human texts (25 non-native learner essays, 10 native student essays, 9 translated Russian prose excerpts), a `writer` column (`native`, `learner`, `translated`) in `human_sources.csv` and `meta.csv`, and a per-writer false-positive table in `run_eval.py`. `eval/extract_extra_human.py` adds them; `eval/make_edit_batch.py` picks 15 model texts for a person to edit by hand (variant `edited`).
- `clichefix init` (starter `.clichefix.toml`, a managed block for coding agents in `AGENTS.md` or another file, refreshable and removable), `--format github|sarif` (workflow annotations and SARIF 2.1.0 with line and column), `--diff-base REV` (count only changed lines; whole-text signals off), and the matching inputs of `action.yml`.
- `--fix-words`: swaps about 30 stock words for the plain word (exact forms only; not inside URLs, names, compounds or code; case and a/an kept; idempotent). Checked on the 350-text corpus: 48 texts changed, no damage found after fixing four problems it exposed (a URL, a product name, "an useful", "highest-use").
- `clichefix rewrite FILE`: optional LLM rewrite with your own `ANTHROPIC_API_KEY`. Prints the result, never touches the file, warns when numbers or links are lost or the length changes, and shows the score before and after.
- `clichefix mcp`: an MCP server over stdio with the tools `check`, `explain`, `anti_prompt` and `fix`; no dependencies, works offline (`docs/mcp.md`).
