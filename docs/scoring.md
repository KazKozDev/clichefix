# How the score is computed

The score shows how templated a text sounds, from 0 to 100. It is built from the flagged places and the whole-text signals ([detectors.md](detectors.md)).

## In short

Every flagged place has a weight. The more weight per 1000 words, the higher the score. A text that triggers several kinds of markers scores a bit higher than one with the same weight in a single kind. The score grows fast at first and flattens near 100.

## Steps


1. Each flagged place has a weight. Add the weights up per category, with the repeat penalty below.
2. Whole-text signals add `weight * 3` to their category. Counter-signals (negative weight) subtract.
3. `density` = total weight per 1000 words. The word count is never taken below 500, so one cliché in a short text does not look like a flood.
4. Bonus for variety: `1 + 0.1 * (categories_hit - 1)`.
5. `score = round(100 * (1 - exp(-density * bonus / 35)))`.
6. Label: under 15 clean, under the mode cut light, under 70 noticeable, otherwise strong. The cut is 29 in fiction, 44 in academic, and 40 otherwise (academic measured 2026-12-13; fiction measured the same day; see docs/corpus-checks.md).

The constant 35 was fitted on the corpus on 2026-12-10. It only moves the balance between false alarms and misses, not the AUC. The repeat-penalty constants below are not fitted yet.

## Text kind (`--mode`)

A mode multiplies the weights of each category before the formula (`data/modes.yaml`). The default is `general`, so scores do not change unless you ask for another mode.

`--mode auto` guesses the mode from the surface of the text:

| the text has | mode |
|---|---|
| the measured academic cues, at 6 points | `academic` |
| code fences, inline code, tables, commands | `docs` |
| a salutation, a sign-off or `Subject:` plus business words | `business` |
| dialogue with speech verbs and narrative pronouns | `fiction` |
| hashtags, mentions, emoji | `social` |
| none of these | `general` |

Academic wins when it clears 6 points, including when the surface also looks like docs. Its category weights match `general`. In that mode the flag cut is 44, participial clauses count only from 10 per 1,000 words, rich vocabulary counts only from MATTR 0.735, and `phr-plays-a-role` does not count. `data/modes.yaml` holds the weights and those three settings. The rule was measured on dev and was not confirmed on a sealed set.

These cues and thresholds are tentative. `eval/run_eval.py --mode auto` shows how often the guess matches the label of the text.

## Repeat penalty

The first two hits of the same marker count at full weight. Each further hit adds `0.15` of the weight, up to twice the marker's weight (`REPEAT_FREE`, `REPEAT_STEP`, `REPEAT_CAP` in `scoring.py`).

Why: one *delve* is normal, the same device again and again is a template. Whole-text detectors (`det-*`) are exempt, because they already measure repetition.

## Model era (`--era`)

With `era` set (a name such as `gpt5`, or a date), markers that list other eras are scaled by 0.75 (next to a listed era) or 0.5 (further away). Markers with no era, detector matches and signals do not change. Without `era` nothing changes. See `eras.py`.
