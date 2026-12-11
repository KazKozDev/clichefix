"""Pick the comments and docstrings out of source code, so that prose in code can be checked like any other text.

`extract(source, suffix)` returns a string of the same length: comment and docstring text stays, everything else
(code, string literals, comment delimiters) becomes spaces, newlines stay. So every offset and line number still points
into the original file. Python is read with `tokenize` and `ast`; other languages with a small scanner that knows line
comments, block comments and string literals (rough: no heredocs, no regex literals, no nested template strings).
License headers at the top of a file are skipped: they are legal text, not prose to edit.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize

MIN_WORDS = 40  # comments are short; below this the score is not meaningful

# suffix -> (line comment markers, block comment (open, close) or None, string quotes)
_C_LIKE = (("//",), ("/*", "*/"), "\"'`")
LANGS: dict[str, tuple[tuple[str, ...], tuple[str, str] | None, str]] = {
    ".js": _C_LIKE, ".jsx": _C_LIKE, ".ts": _C_LIKE, ".tsx": _C_LIKE, ".mjs": _C_LIKE, ".go": _C_LIKE,
    ".java": _C_LIKE, ".kt": _C_LIKE, ".swift": _C_LIKE, ".c": _C_LIKE, ".h": _C_LIKE, ".cpp": _C_LIKE,
    ".hpp": _C_LIKE, ".cs": _C_LIKE, ".rs": _C_LIKE, ".scala": _C_LIKE,
    ".php": (("//", "#"), ("/*", "*/"), "\"'"),
    ".sh": (("#",), None, "\"'"), ".bash": (("#",), None, "\"'"), ".rb": (("#",), None, "\"'"),
}
CODE_SUFFIXES = {".py", *LANGS}

_LEGAL = re.compile(r"copyright|licen[sc]e|spdx|all rights reserved|permission is hereby granted", re.IGNORECASE)
_TOOL = re.compile(r"^\s*(?:noqa|type:|pylint:|pragma|fmt:|isort:|eslint-|prettier-|ts-|@ts-|#!|-\*-)", re.IGNORECASE)


def _blank(source: str, keep: list[tuple[int, int]]) -> str:
    out = [" " if c != "\n" else "\n" for c in source]
    for s, e in keep:
        out[s:e] = source[s:e]
    return "".join(out)


def _drop_legal_header(source: str, spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Drop comment groups at the top of the file (before the first real code) that are license or copyright text."""
    groups: list[list[tuple[int, int]]] = []
    for k, span in enumerate(spans):
        between = source[spans[k - 1][1]:span[0]] if k else source[:span[0]]
        if between.strip(" \t\r\n#/*\"'!-"):  # real code in between: the header region is over
            break
        if k and groups and (between.count("\n") > 1 or '"' in between or "'" in between
                                or "*/" in between):
            groups.append([span])  # a blank line, a string quote or the end of a block comment starts a new group
        elif groups:
            groups[-1].append(span)
        else:
            groups.append([span])
    drop = {sp for g in groups if any(_LEGAL.search(source[a:b]) for a, b in g) for sp in g}
    return [sp for sp in spans if sp not in drop]


def _python(source: str) -> list[tuple[int, int]]:
    offsets = [0]
    for line in source.split("\n"):
        offsets.append(offsets[-1] + len(line) + 1)

    def pos(row: int, col: int) -> int:
        return offsets[row - 1] + col

    spans: list[tuple[int, int]] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT and not _TOOL.match(tok.string.lstrip("#")):
                s, e = pos(*tok.start), pos(*tok.end)
                spans.append((s + len(tok.string) - len(tok.string.lstrip("#")), e))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        tree = None
    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) and node.body:
                first = node.body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                        and isinstance(first.value.value, str) and first.value.end_lineno is not None \
                        and first.value.end_col_offset is not None:
                    s, e = pos(first.value.lineno, first.value.col_offset), pos(first.value.end_lineno, first.value.end_col_offset)
                    raw = source[s:e]
                    quote = re.match(r"^[rRuUbB]*('''|\"\"\"|'|\")", raw)
                    if quote:
                        spans.append((s + len(quote.group(0)), e - len(quote.group(1))))
    return sorted(spans)


def _scan(source: str, lang: tuple[tuple[str, ...], tuple[str, str] | None, str]) -> list[tuple[int, int]]:
    line_marks, block, quotes = lang
    spans: list[tuple[int, int]] = []
    i, n = 0, len(source)
    while i < n:
        ch = source[i]
        if ch in quotes:
            j = i + 1
            while j < n and source[j] != ch and not (source[j] == "\n" and ch != "`"):
                j += 2 if source[j] == "\\" else 1
            i = j + 1
            continue
        mark = next((m for m in line_marks if source.startswith(m, i)), None)
        if mark and not (mark == "#" and source.startswith("#!", i) and i == 0):
            end = source.find("\n", i)
            end = n if end < 0 else end
            if not _TOOL.match(source[i + len(mark):end]):
                spans.append((i + len(mark), end))
            i = end
            continue
        if block and source.startswith(block[0], i):
            end = source.find(block[1], i + len(block[0]))
            end = n if end < 0 else end
            body_start = i + len(block[0])
            spans.append((body_start, end))
            i = end + len(block[1])
            continue
        i += 1
    return spans


def extract(source: str, suffix: str) -> str:
    """Comments and docstrings of `source` with everything else blanked; unknown suffixes come back unchanged."""
    suffix = suffix.lower()
    if suffix == ".py":
        spans = _python(source)
    elif suffix in LANGS:
        spans = _scan(source, LANGS[suffix])
    else:
        return source
    spans = _drop_legal_header(source, spans)
    # the leading `*` of block comment lines and `///` doc markers are decoration, not words
    text = _blank(source, spans)
    return re.sub(r"(?m)^(\s*)[*/]+(?=\s|$)", lambda m: m.group(1) + " " * (len(m.group(0)) - len(m.group(1))), text)
