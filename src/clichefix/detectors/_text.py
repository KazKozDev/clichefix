"""Shared text helpers for detectors. Input is text with code and ignored spans already blanked."""

from __future__ import annotations

import re

WORD = re.compile(r"[A-Za-z][A-Za-z'’-]*|\d+(?:[.,]\d+)*")
_SENT_SPLIT = re.compile(r"(?<=[.!?])[\"')\]”’]*\s+(?=[\"'(\[“‘]?[A-Z0-9])")
_LIST_ITEM = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+")
_HEADING = re.compile(r"^\s*#{1,6}\s+")


_IMAGE = re.compile(r"!\[[^\]\n]*\]\([^)\n]*\)")
_LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\n]*)\)")
_URL = re.compile(r"https?://\S+|www\.\S+")
_TAG = re.compile(r"<[^>\n]{1,200}>")
_CODE_LINE = re.compile(r"^(?:(?: {4}|\t)\S.*|\s*(?:\$|>>>|#!)\s.*|\s*\|.*\|\s*)$", re.MULTILINE)


def _blank(m: re.Match[str]) -> str:
    return " " * len(m.group(0))


def prose(text: str) -> str:
    """Prose view for detectors: images, URLs, HTML tags, indented/command lines and table rows are
    blanked, link markup is blanked but link text stays. Length and offsets are unchanged."""
    text = _IMAGE.sub(_blank, text)
    text = _LINK.sub(lambda m: " " + m.group(1) + " " * (len(m.group(0)) - len(m.group(1)) - 1), text)
    for pat in (_URL, _TAG, _CODE_LINE):
        text = pat.sub(_blank, text)
    return text


def words(text: str) -> list[str]:
    return WORD.findall(text)


def paragraphs(text: str) -> list[str]:
    """Prose paragraphs only: headings, list items and table rows are skipped."""
    out = []
    for block in re.split(r"\n\s*\n", text):
        lines = [ln for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        if all(_HEADING.match(ln) or _LIST_ITEM.match(ln) or ln.lstrip().startswith("|")
               for ln in lines):
            continue
        out.append(" ".join(ln.strip() for ln in lines))
    return out


def sentences(text: str) -> list[str]:
    out: list[str] = []
    for para in paragraphs(text):
        out += [s for s in _SENT_SPLIT.split(para) if len(words(s)) >= 2]
    return out


def list_items(text: str) -> list[list[str]]:
    """Runs of consecutive list items, each item as a string."""
    runs: list[list[str]] = []
    cur: list[str] = []
    for line in text.splitlines():
        if _LIST_ITEM.match(line):
            cur.append(_LIST_ITEM.sub("", line).strip())
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return runs


def cv(values: list[int]) -> float:
    """Coefficient of variation (population std / mean)."""
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    if mean == 0:
        return 0.0
    var = sum((v - mean) ** 2 for v in values) / len(values)
    return var**0.5 / mean
