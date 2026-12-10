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
