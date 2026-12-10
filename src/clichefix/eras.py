"""Model eras: which markers are typical of which generation of models.

Marker words drift as models change (*delve* peaked with GPT-4 and has faded). A marker may list
the eras it belongs to (`era: [gpt4, gpt4o]`); markers with no list apply to every era.

If the caller says which era the text comes from, markers of other eras count less:
- the marker lists that era               -> full weight
- the era is next to a listed one         -> weight x ADJACENT_FACTOR (boundaries are soft)
- anything else                           -> weight x OTHER_FACTOR
Without an era nothing changes. The era dates come from the Wikipedia "Signs of AI writing" page,
which calls the boundaries "not rigid"; the factors are tentative until fitted on the eval corpus.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date

ERAS = ("gpt4", "gpt4o", "gpt5", "gpt6")
# first day of each era after the first; text dated before gpt4 starts is not adjusted
ERA_STARTS = (("gpt4", date(2023, 1, 1)), ("gpt4o", date(2024, 7, 1)),
              ("gpt5", date(2025, 7, 1)), ("gpt6", date(2026, 7, 1)))
ADJACENT_FACTOR = 0.75
OTHER_FACTOR = 0.5
_ISO = re.compile(r"^(\d{4})-(\d{2})(?:-(\d{2}))?$")


def resolve_era(value: str | date | None) -> str | None:
    """An era name, a date (`date` or `YYYY-MM[-DD]`), or None -> an era name or None."""
    if value is None:
        return None
    if isinstance(value, date):
        when = value
    elif value in ERAS:
        return value
    else:
        m = _ISO.match(str(value))
        if not m:
            raise ValueError(f"unknown era {value!r}: use one of {ERAS} or a date like 2025-03")
        try:
            when = date(int(m[1]), int(m[2]), int(m[3] or 1))
        except ValueError as exc:
            raise ValueError(f"bad date {value!r}") from exc
    era = None
    for name, start in ERA_STARTS:
        if when >= start:
            era = name
    return era


def era_factor(marker_eras: tuple[str, ...], era: str | None) -> float:
    if era is None or not marker_eras:
        return 1.0
    if era in marker_eras:
        return 1.0
    at = ERAS.index(era)
    if any(abs(ERAS.index(e) - at) == 1 for e in marker_eras):
        return ADJACENT_FACTOR
    return OTHER_FACTOR


def apply_era(matches: list, markers: list, era: str | None) -> list:
    """Scale dictionary matches by `era_factor`; detector matches and signals are left alone."""
    if era is None:
        return matches
    by_id = {m.id: m.era for m in markers}
    return [replace(x, weight=x.weight * era_factor(by_id.get(x.marker_id, ()), era))
            for x in matches]
