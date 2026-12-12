"""Homoglyphs: Latin letters swapped for look-alikes from other alphabets.

The dictionary matches letters, so one Cyrillic `е` inside "delve" hides the marker while the text
looks the same to a reader (a RAID attack, see docs/evidence-base.md). Matching therefore runs on
a folded copy of the text, character for character, so offsets stay valid, and each word that mixes
alphabets is reported as a finding of its own.

Only words that mix Latin letters with look-alikes are folded. A word written wholly in Cyrillic or
Greek is left alone, so genuine Russian or Greek text in the middle of English is not touched.
A word made only of look-alikes (a lone Cyrillic `а`) is not caught: nothing in it is Latin.
"""

from __future__ import annotations

import re
from dataclasses import replace

from .models import Match

HOMOGLYPH_ID = "det-homoglyph"
HOMOGLYPH_WEIGHT = 1.0  # a disguise, not a style tell; one stray letter (wrong keyboard layout) must not move the score much

# Subset of Unicode UTS #39 confusables: look-alikes of Latin letters that are common in attacks.
_CYRILLIC = {
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T",
    "У": "Y", "Х": "X", "І": "I", "Ј": "J", "Ѕ": "S",
}
_GREEK = {
    "ο": "o", "ν": "v", "ι": "i", "ρ": "p", "α": "a",
    "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N",
    "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X",
}
_TABLE = str.maketrans({**_CYRILLIC, **_GREEK})

_WORD = re.compile(r"[^\W\d_]+")
_ASCII_LETTER = re.compile(r"[A-Za-z]")


def _is_mixed(word: str) -> bool:
    return bool(_ASCII_LETTER.search(word)) and word.translate(_TABLE) != word


def fold(text: str) -> str:
    """Same text with look-alikes inside mixed-alphabet words turned back into Latin letters.

    The result has the same length, so offsets found in it are valid in `text`.
    """
    return _WORD.sub(lambda m: m.group(0).translate(_TABLE) if _is_mixed(m.group(0)) else m.group(0), text)


def mixed_alphabet_spans(text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in _WORD.finditer(text) if _is_mixed(m.group(0))]


def homoglyph_matches(original: str, masked: str) -> list[Match]:
    """One finding per mixed-alphabet word. `masked` is `original` with code and ignored spans blanked."""
    return [
        Match(marker_id=HOMOGLYPH_ID, category="format", family="technical-traces", start=start, end=end,
              text=original[start:end], weight=HOMOGLYPH_WEIGHT,
              explanation_en="A word that mixes Latin letters with look-alikes from another alphabet "
                             "(Cyrillic, Greek). It reads the same but hides the word from text checks.",
              suggestion="(replace the look-alike letters with Latin ones)")
        for start, end in mixed_alphabet_spans(masked)
    ]


def restore_text(matches: list[Match], original: str) -> list[Match]:
    """Matches found in folded text carry folded characters; give them the characters actually written."""
    return [m if original[m.start:m.end] == m.text else replace(m, text=original[m.start:m.end]) for m in matches]
