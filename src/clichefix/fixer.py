"""--fix: automatic fixes that cannot change what the text says.

Only three mechanical things, all outside code (fenced blocks and `inline code` are left alone):
- invisible characters: zero-width space, word joiner, BOM, soft hyphen are removed;
- non-breaking and narrow no-break spaces become ordinary spaces;
- `utm_*` tracking parameters are cut from URLs (chatbots add `?utm_source=chatgpt.com` to links).

Not touched on purpose: dashes and curly quotes. Replacing a dash needs a judgment about the sentence, and on the
eval corpus curly quotes were more common in human texts (54%) than in model texts (32%), so straightening
them would not remove any AI tell. `fix()` is idempotent: running it on its own output changes nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_CODE = re.compile(r"(```.*?```|`[^`\n]+`)", re.DOTALL)
_INVISIBLE = re.compile("[\u200b⁠﻿­]")
_ODD_SPACE = re.compile("[  ]")
_URL = re.compile(r"https?://[^\s<>()\[\]\"']+")
_UTM = re.compile(r"(?<=[?&])utm_[A-Za-z0-9_]*=[^&#\s]*&?")


@dataclass
class FixResult:
    text: str
    changes: dict[str, int] = field(default_factory=dict)  # rule -> how many places changed

    @property
    def changed(self) -> bool:
        return bool(self.changes)


def _strip_utm(url: str) -> str:
    out = _UTM.sub("", url)
    return re.sub(r"[?&]+(?=#|$)", "", out)


def _fix_prose(chunk: str, counts: dict[str, int]) -> str:
    chunk, n = _INVISIBLE.subn("", chunk)
    if n:
        counts["invisible-characters"] = counts.get("invisible-characters", 0) + n
    chunk, n = _ODD_SPACE.subn(" ", chunk)
    if n:
        counts["non-breaking-spaces"] = counts.get("non-breaking-spaces", 0) + n

    def url(m: re.Match) -> str:
        new = _strip_utm(m[0])
        if new != m[0]:
            counts["utm-parameters"] = counts.get("utm-parameters", 0) + 1
        return new

    return _URL.sub(url, chunk)


def fix(text: str) -> FixResult:
    counts: dict[str, int] = {}
    parts = _CODE.split(text)  # odd indexes are the code pieces
    fixed = "".join(p if i % 2 else _fix_prose(p, counts) for i, p in enumerate(parts))
    return FixResult(fixed, counts)


# --- --fix-words: swap single stock words for the plain word the dictionary suggests -------------------------
# Opt-in and deliberately narrow. A swap is made only when all of this holds:
# - the marker is a plain word or phrase (not a regex) and the text matched is exactly its base form
#   (no "delves", "boasts": other endings would need grammar);
# - the dictionary gives one plain replacement, not a list ("crucial -> important, needed"), a note in
#   brackets or a "(delete)" / "(rephrase)" hint;
# - the word is not on the blocklist below, where the swap breaks the next words or changes the sense.
# Case is kept ("Moreover" -> "Also") and a/an is repaired ("an intricate" -> "a complex").

BLOCKLIST = {
    "delve", "embark",          # "delve into" -> "look at into"; "embark on" -> "begin on"
    "myriad", "plethora",       # "a myriad of" -> "a many of"
    "foster", "underscore",     # also a noun / an adjective ("foster care", "an underscore")
    "boast", "harness",         # "harness" is a common noun, "boast" changes person ("boasts a view")
    "paradigm", "landscape",    # "paradigm shift", "landscape photography" are ordinary uses
    "prioritize", "testament",  # "put first" and "proof" need other word order ("a testament to")
}
_PLAIN = re.compile(r"^[a-z][a-z' -]*$")
# The dictionary lists several options for these; the first is a safe default in any sentence.
CURATED = {"crucial": "important", "vital": "important", "moreover": "also", "furthermore": "also",
           "tapestry": "mix", "realm": "area", "seamless": "smooth", "vibrant": "lively"}


def word_swaps() -> dict[str, tuple[str, str]]:
    """marker id -> (lowercase base form, replacement) for the markers that are safe to swap."""
    from .dictionary import load_markers

    swaps: dict[str, tuple[str, str]] = {}
    for m in load_markers():
        if m.kind == "regex":
            continue
        base = m.pattern.lower()
        s = CURATED.get(base) or (m.suggestion or "").strip()
        if not s or not _PLAIN.match(s) or " or " in f" {s} ":
            continue
        if base in BLOCKLIST or base == s:
            continue
        swaps[m.id] = (base, s)
    return swaps


def _match_case(old: str, new: str) -> str:
    if old.isupper() and len(old) > 1:
        return new.upper()
    return new[:1].upper() + new[1:] if old[:1].isupper() else new


_ARTICLE = re.compile(r"\b(a|an)(\s+)$", re.IGNORECASE)
_CONSONANT_SOUND = re.compile(r"(?:use|usu|uni|uti|eu|one\b|once\b)", re.IGNORECASE)  # "a useful", "a unique"
_URL_LIKE = re.compile(r"(?:https?://|www\.)\S+|\b[\w.-]+@[\w.-]+\b|\S*[/\\]\S*\.\w{1,5}\b")
_SENTENCE_START = re.compile(r"(?:^|[.!?:]\s+|\n\s*(?:[#>*+-]+\s*|\d+[.)]\s*)?|^\s*(?:[#>*+-]+\s*)?)$")


def _is_safe_spot(text: str, start: int, end: int, urls: list[tuple[int, int]]) -> bool:
    if any(a <= start and end <= b for a, b in urls):
        return False
    before = text[start - 1] if start else ""
    after = text[end] if end < len(text) else ""
    if (before and before in "-/_@=#%<$\\") or (after and after in "-/_@=%>\\"):
        return False  # part of a compound, a path, a handle ("highest-leverage")
    if after == "." and text[end + 1:end + 2].isalnum():
        return False  # file name or dotted name
    # a capital in mid-sentence is probably a name: "the Elevate Pro"
    return not (text[start].isupper() and not _SENTENCE_START.search(text[max(0, start - 12):start]))


def fix_words(text: str, matches) -> FixResult:
    """Apply the safe swaps to `text` for the given matches (from `analyze`, same text). Idempotent."""
    swaps = word_swaps()
    edits: list[tuple[int, int, str]] = []
    counts: dict[str, int] = {}
    urls = [(u.start(), u.end()) for u in _URL_LIKE.finditer(text)]
    for m in sorted(matches, key=lambda x: x.start):
        pair = swaps.get(m.marker_id)
        if not pair or m.text.lower() != pair[0] or not _is_safe_spot(text, m.start, m.end, urls):
            continue
        if edits and m.start < edits[-1][1]:
            continue
        edits.append((m.start, m.end, _match_case(m.text, pair[1])))
        counts[pair[0]] = counts.get(pair[0], 0) + 1
    out = text
    for start, end, new in reversed(edits):
        before = out[:start]
        art = _ARTICLE.search(before)
        if art:  # "an intricate" -> "a complex"
            want = "an" if new[:1].lower() in "aeiou" and not _CONSONANT_SOUND.match(new) else "a"
            if art.group(1).lower() != want:
                word = want.capitalize() if art.group(1)[0].isupper() else want
                before = before[:art.start()] + word + art.group(2)
        out = before + new + out[end:]
    return FixResult(out, {f"word:{k}": v for k, v in counts.items()})
