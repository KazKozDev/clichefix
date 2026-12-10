"""Technical traces measured over the whole text: em-dash density, mixed quotes, Title Case
headings. Em-dash data is vendor (Pangram: 17-45 vs 2-5 per 10,000 words) and model-dependent."""

from __future__ import annotations

import re

from ..models import Signal
from ._text import words

MIN_WORDS = 150
MIN_DASHES = 3  # density from one or two dashes is noise, whatever the length
_SMALL = {"a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "at", "for", "with",
          "by", "from", "as", "is", "vs", "via", "nor"}


def _sig(id_, family, weight, ev, value, thr, en) -> Signal:
    return Signal(id=id_, category="format", family=family, weight=weight, evidence=ev,
                  value=round(value, 3), threshold=thr, explanation_en=en)


def _title_case(line: str) -> bool:
    ws = [w for w in re.findall(r"[A-Za-z][A-Za-z'’-]*", line) if w.lower() not in _SMALL]
    return len(ws) >= 3 and all(w[0].isupper() for w in ws)


def detect(text: str) -> list[Signal]:
    out: list[Signal] = []
    n = len(words(text))
    if n >= MIN_WORDS:
        dashes = text.count("—")
        per_10k = dashes / n * 10_000
        for limit, weight in ((30, 3.0), (15, 2.0)):
            if dashes >= MIN_DASHES and per_10k >= limit:
                out.append(_sig(
                    "tec-em-dash-density", "typography", weight, "B", per_10k, limit,
                    "High em-dash density (humans: 2-5 per 10,000 words). Depends on model and date: "
                    "Gemini 3 Pro uses fewer than humans."))
                break
    if re.search(r'"[^"\n]{2,}"', text) and re.search(r"[“”][^“”\n]{2,}[“”]", text):
        out.append(_sig("tec-mixed-quotes", "typography", 2.0, "C", 1.0, 1.0,
                        "Both straight and curly quotes in one text: a sign of pasted text."))
    heads = re.findall(r"^#{1,6}\s+(.+)$", text, re.MULTILINE)
    if len(heads) >= 3 and sum(_title_case(h) for h in heads) / len(heads) >= 0.8:
        out.append(_sig("tec-title-case-headings", "typography", 2.0, "C",
                        sum(_title_case(h) for h in heads) / len(heads), 0.8,
                        "Every heading in Title Case."))
    return out
