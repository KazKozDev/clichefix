"""Spans that must not be checked.

Blanked before any matching, with offsets unchanged:
- fenced code (```), inline code (`x`)
- ``<!-- clichefix: off -->`` ... ``<!-- clichefix: on -->`` blocks
- a line carrying ``clichefix: ignore`` (any comment style), or the line after ``clichefix: ignore-next``
- block quotes (lines starting with ``>``) and, optionally, inline "quoted" passages
"""

from __future__ import annotations

import re

SKIP_QUOTES = ("none", "block", "all")

_FENCED = re.compile(r"```.*?```", re.DOTALL)
_INLINE = re.compile(r"`[^`\n]+`")
_OFF_ON = re.compile(r"<!--\s*clichefix:\s*off\s*-->.*?<!--\s*clichefix:\s*on\s*-->",
                     re.DOTALL | re.IGNORECASE)
_IGNORE_NEXT = re.compile(r"^.*clichefix:\s*ignore-next(?![\w-]).*(?:\n.*)?", re.IGNORECASE | re.MULTILINE)
_IGNORE_LINE = re.compile(r"^.*clichefix:\s*ignore(?![\w-]).*$", re.IGNORECASE | re.MULTILINE)
_BLOCK_QUOTE = re.compile(r"^[ \t]*>.*$", re.MULTILINE)
_INLINE_QUOTE = re.compile(r"\"[^\"\n]{12,}\"|“[^”\n]{12,}”")


def mask_excluded(text: str, skip_quotes: str = "block") -> str:
    """Replace excluded spans with spaces, keeping offsets identical to the original text."""
    if skip_quotes not in SKIP_QUOTES:
        raise ValueError(f"skip_quotes must be one of {SKIP_QUOTES}, got {skip_quotes!r}")
    patterns = [_FENCED, _OFF_ON, _INLINE, _IGNORE_NEXT, _IGNORE_LINE]
    if skip_quotes in ("block", "all"):
        patterns.append(_BLOCK_QUOTE)
    if skip_quotes == "all":
        patterns.append(_INLINE_QUOTE)
    for pattern in patterns:
        text = pattern.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
    return text


def phrase_spans(text: str, phrases) -> list[tuple[int, int]]:
    """Case-insensitive, whitespace-tolerant spans of whole-word phrase occurrences."""
    spans: list[tuple[int, int]] = []
    for phrase in phrases:
        body = r"\s+".join(re.escape(w) for w in phrase.split())
        if body:
            spans += [(h.start(), h.end())
                      for h in re.finditer(rf"(?<!\w){body}(?!\w)", text, re.IGNORECASE)]
    return spans
