"""Prepare a git commit message for checking: hide what git or tools write, keep what a person (or agent) wrote.

Hidden, by blanking with spaces so that every offset and line number stays the same:
- lines starting with `#` (git strips them) and everything under the scissors line;
- the trailer block at the end (`Co-Authored-By:`, `Signed-off-by:`, `Fixes #12` ...);
- a whole generated message: `Merge ...`, `Revert "..."`, `fixup!`, `squash!`.
"""

from __future__ import annotations

import re

MIN_WORDS = 20  # below this a commit message is too short to score; the usual 150 would warn on every commit
_TRAILER = re.compile(r"^(?:[A-Za-z][A-Za-z-]*:\s+\S|(?:Fixes|Closes|Resolves|Refs?)\s+\S*#\d+)")
_GENERATED = re.compile(r"^(?:Merge |Revert \"|fixup! |squash! |amend! )")
_SCISSORS = re.compile(r"^# -+ >8 -+$")


def _blank(line: str) -> str:
    return " " * len(line)


def mask(text: str) -> str:
    lines = text.split("\n")
    first = next((ln for ln in lines if ln.strip() and not ln.startswith("#")), "")
    if _GENERATED.match(first):
        return "\n".join(_blank(ln) for ln in lines)
    cut = next((i for i, ln in enumerate(lines) if _SCISSORS.match(ln)), len(lines))
    out = [_blank(ln) if i >= cut or ln.startswith("#") else ln for i, ln in enumerate(lines)]
    # trailer block: the last paragraph, if every non-blank line looks like a trailer and it is not the only paragraph
    end = max((i for i, ln in enumerate(out) if ln.strip()), default=-1)
    start = end
    while start >= 0 and out[start].strip():
        start -= 1
    block = out[start + 1:end + 1]
    if start >= 0 and block and all(_TRAILER.match(ln) for ln in block):
        for i in range(start + 1, end + 1):
            out[i] = _blank(out[i])
    return "\n".join(out)
