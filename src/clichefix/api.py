"""Public entry point: analyze(text)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from .context import mask_excluded, phrase_spans
from .detectors import classifier as classifier_detector
from .detectors import grammar as grammar_detector
from .detectors import predictability as predictability_detector
from .detectors import run_all
from .dictionary import dictionary_version, load_markers
from .eras import apply_era, resolve_era
from .homoglyphs import fold, homoglyph_matches, restore_text
from .logistic import THRESHOLD, logistic_value
from .matcher import find_matches
from .models import CATEGORIES, Report, Signal
from .modes import AUTO, apply_academic, apply_mode, detect_mode
from .scoring import SHORT_TEXT_WORDS, contributions, label_for, score_matches

_WORD = re.compile(r"[A-Za-z0-9'’-]+")


def analyze(text: str, *, mode: str = "general", dictionary_dir: Path | None = None,
            detectors: bool = True, skip_quotes: str = "block",
            disable: Iterable[str] = (), allow: Iterable[str] = (),
            era: str | date | None = None, grammar: str | bool = False,
            filename: str | None = None, classifier: str | bool = False,
            predictability: tuple[str, str] | bool = False,
            categories: Iterable[str] | None = None, min_weight: float = 0.0,
            short_text_words: int = SHORT_TEXT_WORDS, score: str = "hand") -> Report:
    """Analyze `text`.

    disable: marker ids, categories or detector signal ids to ignore.
    allow: words or phrases that are never flagged (case-insensitive).
    skip_quotes: "none", "block" (lines starting with >), or "all" (also "quoted" passages).
    era: model era of the text ("gpt4", "gpt4o", "gpt5", "gpt6") or a date ("2025-03"); markers
        typical of other eras count less (see eras.py). None: no adjustment.
    grammar: True or a spaCy model name turns on grammar analysis (participial clauses,
        nominalizations, agentless passives; needs `pip install clichefix[nlp]` and a model, raises
        GrammarUnavailable otherwise). Off by default so scores do not depend on what is installed.
    filename: optional name of the source file; only used as a hint when mode="auto".
    classifier: True or a model folder/name turns on the optional AI-text classifier (needs `clichefix[classifier]`
        and a model on disk, raises ClassifierUnavailable otherwise). It fills `Report.ai_likelihood` and never
        changes the score.
    predictability: True, or an (observer, performer) pair of language-model folders/names, adds the Binoculars
        score of the text (needs `clichefix[classifier]` and two models on disk, heavy: raises
        PredictabilityUnavailable otherwise). It fills `Report.predictability` and never changes the score.
        Texts under 100 words are skipped with a warning.

    categories: keep only these categories (lexical, phrasal, structural, format, tonal, fiction, human);
        None keeps all. Hits and signals of other categories are dropped before scoring, so the score changes.
    min_weight: drop hits and signals whose effective weight (after mode and era) is below this; the score
        is computed from what is left.

    short_text_words: texts under this many words get the "score is less reliable" warning (default 150).

    mode: general, academic, business, fiction, social, docs, or "auto" to guess from the text
        (see modes.detect_mode). Academic uses cut 44 and the three structural drops in modes.yaml.

    score: "hand" (default, 0-100, cuts 29 fiction / 44 academic / 40 other) or "logistic"
        (frozen batch-1 dot product). Logistic fills logistic_score and does not replace the hand score.
    """
    if score not in ("hand", "logistic"):
        raise ValueError(f"unknown score {score!r}; choose hand or logistic")
    keep = None if categories is None else set(categories)
    if keep is not None and keep - {*CATEGORIES, "human"}:
        raise ValueError(f"unknown categories {sorted(keep - {*CATEGORIES, 'human'})}; "
                         f"choose from {[*CATEGORIES, 'human']}")
    detected = mode == AUTO
    if detected:
        mode = detect_mode(text, filename)
    era = resolve_era(era)
    markers = load_markers(dictionary_dir)
    masked = mask_excluded(text, skip_quotes)  # same length as text, excluded spans blanked
    checked = fold(masked)  # look-alike letters back to Latin, still the same length
    matches = find_matches(checked, markers)
    signals: list[Signal] = []
    if detectors:
        nlp = None
        if grammar:
            model = grammar_detector.DEFAULT_MODEL if grammar is True else grammar
            nlp = grammar_detector.load_nlp(model)
        det_matches, signals = run_all(checked, nlp)
        matches = sorted(matches + det_matches, key=lambda m: (m.start, -(m.end - m.start)))
    matches = sorted(restore_text(matches, text) + homoglyph_matches(text, masked),
                     key=lambda m: (m.start, -(m.end - m.start)))
    disabled = set(disable)
    if disabled:
        matches = [m for m in matches if m.marker_id not in disabled and m.category not in disabled]
        signals = [x for x in signals if x.id not in disabled and x.category not in disabled]
    allowed = phrase_spans(checked, allow)
    if allowed:
        matches = [m for m in matches
                   if not any(s <= m.start and m.end <= e for s, e in allowed)]
    matches = apply_era(matches, markers, era)
    matches = apply_mode(matches, mode)
    signals = apply_mode(signals, mode)
    matches, signals = apply_academic(matches, signals, mode)
    if keep is not None:
        matches = [m for m in matches if m.category in keep]
        signals = [x for x in signals if x.category in keep]
    if min_weight > 0:
        matches = [m for m in matches if m.weight >= min_weight]
        signals = [x for x in signals if abs(x.weight) >= min_weight]
    words = len(_WORD.findall(fold(text)))
    hand_score, cat_scores, density = score_matches(matches, words, signals)
    warnings = []
    if words < short_text_words:
        warnings.append(f"Under {short_text_words} words: the score is less reliable "
                        "(whole-text signals need more text).")
    ai_likelihood = classifier_name = None
    if classifier:
        classifier_name = classifier_detector.DEFAULT_MODEL if classifier is True else str(classifier)
        ai_likelihood = classifier_detector.probability(text, classifier_name)
    predictability_value, predictability_models = None, None
    if predictability:
        if words < predictability_detector.MIN_WORDS:
            warnings.append(f"Under {predictability_detector.MIN_WORDS} words: the predictability number is "
                            "skipped (too noisy on short text).")
        else:
            observer, performer = (
                (predictability_detector.DEFAULT_OBSERVER, predictability_detector.DEFAULT_PERFORMER)
                if isinstance(predictability, bool) else predictability)
            predictability_value = predictability_detector.score(text, observer, performer)
            predictability_models = f"{observer} + {performer}"
    named = contributions(matches, words, signals)
    logistic = None
    if score == "logistic":
        logistic = logistic_value(SimpleNamespace(category_scores=cat_scores, contributions=named))
    return Report(score=hand_score, label=label_for(hand_score, mode), words=words, matches=matches,
                  signals=signals, category_scores=cat_scores, density_per_1000=density, mode=mode, mode_detected=detected,
                  ai_likelihood=ai_likelihood, classifier_model=classifier_name,
                  predictability=predictability_value, predictability_models=predictability_models,
                  contributions=named, warnings=warnings,
                  dictionary_version=dictionary_version(), score_name=score,
                  logistic_score=logistic, logistic_cut=THRESHOLD if score == "logistic" else None)
