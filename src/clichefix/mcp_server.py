"""A small MCP server (stdio) so coding agents can call clichefix as a tool: `clichefix mcp`.

No dependencies: it speaks the Model Context Protocol (JSON-RPC 2.0, one JSON message per line) directly.
Tools: check, explain, anti_prompt, fix. Everything runs locally; no text leaves the machine.
Register it in an MCP client with the command `clichefix mcp` (or `python -m clichefix.mcp_server`).
"""

from __future__ import annotations

import json
import sys
from typing import Any

from . import __version__, antiprompt, fixer
from .api import analyze
from .dictionary import load_markers
from .report.jsonout import to_dict

PROTOCOL = "2024-11-05"
MAX_CHARS = 400_000

_TEXT = {"type": "string", "description": "The prose to check."}
_MODE = {"type": "string", "enum": ["general", "business", "fiction", "social", "docs", "auto"],
         "description": "What kind of text it is (default general; auto guesses)."}

TOOLS: list[dict[str, Any]] = [
    {"name": "check", "description": "Find stock LLM phrasing in a text. Returns a 0-100 score, a label and every flagged "
                                     "place with the reason and a suggestion. An editing aid, not an AI detector.",
     "inputSchema": {"type": "object", "properties": {"text": _TEXT, "mode": _MODE,
                     "min_weight": {"type": "number", "description": "Ignore weak hits below this weight (0-5)."}},
                     "required": ["text"]}},
    {"name": "explain", "description": "Explain one dictionary marker by id (the `marker_id` of a hit), or look up a word "
                                        "or phrase.", "inputSchema": {"type": "object", "properties": {
                         "marker": {"type": "string", "description": "A marker id such as lex-delve, or a word."}},
                         "required": ["marker"]}},
    {"name": "anti_prompt", "description": "Build a short 'avoid these' block for a writing prompt from what the check "
                                           "found in a draft.", "inputSchema": {"type": "object", "properties": {
                            "text": _TEXT, "mode": _MODE}, "required": ["text"]}},
    {"name": "fix", "description": "Apply the safe mechanical fixes (invisible characters, no-break spaces, utm_* in "
                                    "URLs) and optionally swap a short list of stock words. Returns the new text.",
     "inputSchema": {"type": "object", "properties": {"text": _TEXT, "words": {
         "type": "boolean", "description": "Also swap stock words for plain ones (leverage -> use)."}},
                     "required": ["text"]}},
]


class ToolError(Exception):
    pass


def _text_arg(args: dict) -> str:
    text = args.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ToolError("`text` must be a non-empty string")
    if len(text) > MAX_CHARS:
        raise ToolError(f"text is longer than {MAX_CHARS} characters; split it")
    return text


def _check(args: dict) -> Any:
    kw: dict[str, Any] = {"mode": args.get("mode") or "general"}
    if args.get("min_weight"):
        kw["min_weight"] = float(args["min_weight"])
    try:
        return to_dict(analyze(_text_arg(args), **kw))
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


def _explain(args: dict) -> Any:
    q = str(args.get("marker", "")).strip().lower()
    if not q:
        raise ToolError("`marker` is required")
    markers = load_markers()
    hits = [m for m in markers if m.id.lower() == q] or [
        m for m in markers if m.kind != "regex" and m.pattern.lower() == q]
    if not hits:
        hits = [m for m in markers if q in m.id.lower() or (m.kind != "regex" and q in m.pattern.lower())][:5]
    if not hits:
        raise ToolError(f"no marker matches {q!r}")
    return [{"id": m.id, "category": m.category, "kind": m.kind, "pattern": m.pattern, "weight": m.weight,
             "evidence": m.evidence, "why": m.explanation_en, "example": m.example, "suggestion": m.suggestion}
            for m in hits]


def _anti_prompt(args: dict) -> Any:
    block = antiprompt.build(analyze(_text_arg(args), mode=args.get("mode") or "general"))
    return {"anti_prompt": block or "", "note": "" if block else "nothing found to ban"}


def _fix(args: dict) -> Any:
    text = _text_arg(args)
    done = fixer.fix(text)
    if args.get("words"):
        swapped = fixer.fix_words(done.text, analyze(done.text).matches)
        done = fixer.FixResult(swapped.text, {**done.changes, **swapped.changes})
    return {"text": done.text, "changes": done.changes, "changed": done.changed}


HANDLERS = {"check": _check, "explain": _explain, "anti_prompt": _anti_prompt, "fix": _fix}


def _call(name: str, args: dict) -> dict:
    handler = HANDLERS.get(name)
    if not handler:
        return {"isError": True, "content": [{"type": "text", "text": f"unknown tool {name!r}"}]}
    try:
        result = handler(args if isinstance(args, dict) else {})
    except ToolError as exc:
        return {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
    return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}]}


def handle(msg: dict) -> dict | None:
    """One JSON-RPC message in, the response out (None for notifications)."""
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:  # notification (e.g. notifications/initialized): no reply
        return None

    def ok(result: dict) -> dict:
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    if method == "initialize":
        return ok({"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                   "serverInfo": {"name": "clichefix", "version": __version__}})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        params = msg.get("params") or {}
        return ok(_call(str(params.get("name", "")), params.get("arguments") or {}))
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def serve(stdin=None, stdout=None) -> int:
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
            reply = handle(msg) if isinstance(msg, dict) else {
                "jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(serve())
