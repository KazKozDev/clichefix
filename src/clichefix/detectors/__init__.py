"""Whole-text detectors. Each module exposes detect(text) -> list[Match | Signal].

Input text has code and ignored spans already blanked (offsets unchanged). Every threshold here
is tentative until it is fitted on the eval corpus (see docs/detectors.md).
"""

from __future__ import annotations

from ..models import Match, Signal
from . import (
    batch_rules,
    diversity,
    grammar,
    human,
    repetition,
    rhythm,
    specificity,
    structure,
    syntax,
    technical,
)
from ._text import prose

DETECTORS = (rhythm, structure, repetition, specificity, technical, syntax, human, diversity, batch_rules)


def run_all(text: str, nlp=None) -> tuple[list[Match], list[Signal]]:
    """Run the whole-text detectors. With a spaCy pipeline (`nlp`) the grammar detector replaces
    the regex proxy in `syntax`."""
    matches: list[Match] = []
    signals: list[Signal] = []
    clean = prose(text)
    if nlp is not None:
        signals += grammar.detect(clean, nlp)
    for det in DETECTORS:
        if nlp is not None and det is syntax:
            continue
        # technical works on the raw text (dashes, quotes, headings); the rest on prose only
        for item in det.detect(text if det is technical else clean):
            (matches if isinstance(item, Match) else signals).append(item)
    return matches, signals
