"""`clichefix rewrite`: ask an LLM to rewrite the flagged places, with your own API key or a local model.

Nothing here runs unless you call the command. The text is sent to the Anthropic API (api.anthropic.com) with
the findings of the check, so the model knows what to avoid; with `base_url` it goes to a server of your choice
instead (Ollama, LM Studio, llama.cpp: anything that speaks the OpenAI chat format), so a local model never
sends it off your machine. The result is printed, never written over your file.
Every answer is checked again by the clichefix engine (not by the model). If places are still flagged, the model is
asked once more about those places only, up to `max_rounds`. A later round is kept only if it loses no numbers or
links and lowers the score, so the loop cannot make the text worse.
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
from .api import analyze
from .models import Report

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_WORDS = 6000
CLEAN = 15  # below this score the text counts as clean (see scoring.md): no more rounds
MAX_PLACES = 20

PROMPT = """You are editing a draft. Rewrite it so it reads like a careful human wrote it.

Rules:
- Keep every fact, number, name, date, quote, link and the structure (headings, lists, code) exactly as they are.
- Change only wording and sentence shape. Do not add claims, examples or advice that are not in the draft.
- Prefer plain, specific words. Vary sentence length. Cut filler instead of replacing it with other filler.
- Keep the language, the tone and the person ("I", "we", "you") of the draft. Keep the length within 10%.
- Output only the rewritten draft. Never write anything about these rules or the word list.

Draft:
<<<
{text}
>>>
{avoid}"""

FIX_PROMPT = """This text was already edited once. Fix what is wrong with it.
{places}{problems}
Rewrite only the sentences that need it. Copy every other sentence exactly as it is.
Keep every fact, number, name, link and the structure. Do not add claims. Keep the length of the original.
Output only the text, with no preface or comment.

{avoid}

Original draft, for facts and length:
<<<
{original}
>>>

Text to fix:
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
    scores: list[int]  # score of the original, then of every round that was kept
    ok: bool = True    # False: the kept text still has lost facts or a big length change; do not trust the score


def _post(url: str, headers: dict, body: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RewriteError(f"the server answered {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RewriteError(f"cannot reach the server: {exc}") from exc


_NUM = re.compile(r"\d[\d.,]*")
_URL = re.compile(r"https?://[^\s)>\]]+")


_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"]


def _kept(number: str, new: str) -> bool:
    """A number counts as kept when it is still there as digits, or spelled out (3 -> three) for 0..20."""
    if number in new:
        return True
    return number.isdigit() and int(number) < len(_WORDS) and re.search(rf"\b{_WORDS[int(number)]}\b", new, re.IGNORECASE) is not None


def lost_facts(old: str, new: str) -> list[str]:
    """Numbers and links present in `old` but missing from `new`."""
    out = [f"number {n.rstrip('.,')}" for n in set(_NUM.findall(old)) if not _kept(n.rstrip(".,"), new)]
    out += [f"link {u}" for u in set(_URL.findall(old)) if u not in new]
    return sorted(out)


def _places(report: Report) -> str:
    seen: dict[str, None] = {}
    for m in report.matches:
        seen.setdefault(f"- '{m.text}': {m.explanation_en}", None)
    for sig in report.signals:
        if sig.weight > 0:
            seen.setdefault(f"- (whole text) {sig.explanation_en}", None)
    return "\n".join(list(seen)[:MAX_PLACES])


def _ask(prompt: str, key: str | None, model: str | None, words: int, transport: Transport,
         base_url: str | None = None) -> str:
    tokens = min(16000, int(words * 2.5) + 500 + (6000 if base_url else 0))  # local reasoning models think first
    messages = [{"role": "user", "content": prompt}]
    if base_url:  # a local (or any OpenAI-compatible) server
        headers = {"content-type": "application/json"}
        if key:
            headers["authorization"] = f"Bearer {key}"
        data = transport(base_url.rstrip("/") + "/chat/completions", headers,
                         {"model": model, "max_tokens": tokens, "messages": messages})
        try:
            out = data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise RewriteError("unexpected answer from the server") from exc
    else:
        data = transport(API_URL, {"x-api-key": key or "", "anthropic-version": "2023-06-01",
                                   "content-type": "application/json"},
                         {"model": model or os.environ.get("CLICHEFIX_REWRITE_MODEL") or DEFAULT_MODEL,
                          "max_tokens": tokens, "messages": messages})
        try:
            out = "".join(b["text"] for b in data["content"] if b.get("type") == "text").strip()
        except (KeyError, TypeError) as exc:
            raise RewriteError("unexpected answer from the API") from exc
    if not out:
        raise RewriteError("the model returned no text" + (" (a reasoning model may have used all its tokens "
                           "thinking: try another model)" if base_url else ""))
    return re.sub(r"^<<<\s*|\s*>>>$", "", out).strip()


def _problems(old: str, new: str) -> list[str]:
    found = [f"lost in the rewrite: {x}" for x in lost_facts(old, new)]
    ratio = len(new.split()) / max(1, len(old.split()))
    if not 0.7 <= ratio <= 1.3:
        found.append(f"length changed by {round((ratio - 1) * 100)}%")
    return found


def rewrite(text: str, report: Report, *, api_key: str | None = None, model: str | None = None,
            transport: Transport = _post, max_rounds: int = 3, mode: str = "general",
            base_url: str | None = None) -> Rewritten:
    base_url = base_url or os.environ.get("CLICHEFIX_REWRITE_URL")
    if base_url:
        key = api_key
        model = model or os.environ.get("CLICHEFIX_REWRITE_MODEL")
        if not model:
            raise RewriteError("a local server needs a model name: pass --model (for Ollama, for example qwen3:4b-instruct-2507-q4_K_M)")
    else:
        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise RewriteError("set ANTHROPIC_API_KEY (your own key) to use rewrite, or use a local model with "
                               "--base-url; nothing was sent")
    if report.words > MAX_WORDS:
        raise RewriteError(f"the text has {report.words} words; rewrite takes at most {MAX_WORDS}. Split the file.")
    tail = "\n" if text.endswith("\n") else ""
    best, best_report = text, report
    best_problems: list[str] = []
    scores, warnings = [report.score], []
    for n in range(1, max(1, max_rounds) + 1):
        if n == 1:
            avoid = antiprompt.build(best_report)
            prompt = PROMPT.format(avoid=("\nStock phrases the draft uses, for you only (do not repeat them and do not mention this list):\n"
                                          + avoid) if avoid else "", text=text)
        else:
            flagged = bool(best_report.matches) or any(s.weight > 0 for s in best_report.signals)
            if not best_problems and (best_report.score < CLEAN or not flagged):
                break
            places = _places(best_report)
            prompt = FIX_PROMPT.format(
                places=("These places still sound templated:\n" + places + "\n") if places else "",
                problems=("Repair these problems: " + "; ".join(best_problems) + ".\n") if best_problems else "",
                avoid=antiprompt.build(best_report), original=text, text=best)
        out = _ask(prompt, key, model, report.words, transport, base_url) + tail
        problems = _problems(text, out)  # always against the original, so changes cannot add up
        new_report = analyze(out, mode=mode)
        better = not problems and (bool(best_problems) or new_report.score < best_report.score)
        if n > 1 and not better:
            warnings.append(f"round {n} dropped: " + ("; ".join(problems) if problems else "the score did not improve"))
            break
        best, best_report, best_problems = out, new_report, problems
        scores.append(new_report.score)
    warnings += best_problems
    return Rewritten(best, warnings, scores, ok=not best_problems)
