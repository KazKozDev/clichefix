"""`clichefix rewrite`: ask an LLM to rewrite the flagged places, with your own API key.

Nothing here runs unless you call the command. The text is sent to the Anthropic API (api.anthropic.com) with
the findings of the check, so the model knows what to avoid; the result is printed, never written over your file.
The rewrite is rescored and checked for lost numbers and links, because a rewrite must not change the facts.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from . import antiprompt
from .models import Report

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_WORDS = 6000

PROMPT = """You are editing a draft. Rewrite it so it reads like a careful human wrote it.

Rules:
- Keep every fact, number, name, date, quote, link and the structure (headings, lists, code) exactly as they are.
- Change only wording and sentence shape. Do not add claims, examples or advice that are not in the draft.
- Prefer plain, specific words. Vary sentence length. Cut filler instead of replacing it with other filler.
- Keep the language, the tone and the person ("I", "we", "you") of the draft. Keep the length within 10%.
- Output only the rewritten text, with no preface or comment.

{avoid}

Draft:
<<<
{text}
>>>"""

Transport = Callable[[str, dict, dict], dict]


class RewriteError(RuntimeError):
    pass


@dataclass
class Rewritten:
    text: str
    warnings: list[str]


def _post(url: str, headers: dict, body: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RewriteError(f"the API answered {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RewriteError(f"cannot reach the API: {exc}") from exc


_NUM = re.compile(r"\d[\d.,]*")
_URL = re.compile(r"https?://[^\s)>\]]+")


def lost_facts(old: str, new: str) -> list[str]:
    """Numbers and links present in `old` but missing from `new`."""
    out = [f"number {n.rstrip('.,')}" for n in set(_NUM.findall(old)) if n.rstrip(".,") not in new]
    out += [f"link {u}" for u in set(_URL.findall(old)) if u not in new]
    return sorted(out)


def rewrite(text: str, report: Report, *, api_key: str | None = None, model: str | None = None,
            transport: Transport = _post) -> Rewritten:
    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RewriteError("set ANTHROPIC_API_KEY (your own key) to use rewrite; nothing was sent")
    if report.words > MAX_WORDS:
        raise RewriteError(f"the text has {report.words} words; rewrite takes at most {MAX_WORDS}. Split the file.")
    avoid = antiprompt.build(report)
    prompt = PROMPT.format(avoid=("The check found these stock phrases; avoid them and their near relatives:\n" + avoid)
                           if avoid else "", text=text)
    data = transport(API_URL, {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                     {"model": model or os.environ.get("CLICHEFIX_REWRITE_MODEL") or DEFAULT_MODEL,
                      "max_tokens": min(16000, int(report.words * 2.5) + 500),
                      "messages": [{"role": "user", "content": prompt}]})
    try:
        out = "".join(b["text"] for b in data["content"] if b.get("type") == "text").strip()
    except (KeyError, TypeError) as exc:
        raise RewriteError("unexpected answer from the API") from exc
    if not out:
        raise RewriteError("the API returned no text")
    out = re.sub(r"^<<<\s*|\s*>>>$", "", out).strip() + ("\n" if text.endswith("\n") else "")
    warnings = [f"lost in the rewrite: {x}" for x in lost_facts(text, out)]
    ratio = len(out.split()) / max(1, len(text.split()))
    if not 0.7 <= ratio <= 1.3:
        warnings.append(f"length changed by {round((ratio - 1) * 100)}%")
    return Rewritten(out, warnings)
