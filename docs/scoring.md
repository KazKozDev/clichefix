# Score formula (tentative: constants are not fitted yet)

0. Whole-text `Signal`s (see [detectors.md](detectors.md)) add `weight * 3` to their category; negative signals subtract.
1. Sum match weights per category, with a repeat penalty (below); `density` = total weight per 1000 words, with the word count floored at 500 so one cliché in a short text does not look like a flood.
2. Diversity bonus: `1 + 0.1 * (categories_hit - 1)`.
3. `score = round(100 * (1 - exp(-density * bonus / 35)))`.
4. Labels: <15 clean, <40 light, <70 noticeable, else strong.

Modes (`--mode`) multiply weights per category before this formula (`data/modes.yaml`).
`--mode auto` first guesses the mode from surface cues (`modes.detect_mode`): code fences, inline code, tables and commands mean `docs`; salutation, sign-off or `Subject:` plus business words mean `business`; dialogue with speech verbs and narrative pronouns means `fiction`; hashtags, mentions and emoji mean `social`; anything else is `general`. The cues and bars are tentative; `eval/run_eval.py --mode auto` reports how often the guess matches the genre label. The default stays `general`, so scores do not change unless you ask.

## Repeat penalty

The first two hits of the same marker count at full weight. Each further hit weighs `0.15` more, up to 2× the marker's weight (`REPEAT_FREE`, `REPEAT_STEP`, `REPEAT_CAP` in `scoring.py`). Reason: one *delve* is normal; the same device again and again is a template. Whole-text detectors (`det-*`) are exempt, because they already measure repetition.

## Era

With `era` set (a name such as `gpt5`, or a date), dictionary markers that list other eras are scaled by 0.75 (the era is next to a listed one) or 0.5 (further away); markers with no era, detector matches and signals are unchanged. Without `era` nothing changes. See `eras.py`.

TODO: fit the constants on the eval corpus.
