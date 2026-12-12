"""Build an instruction for an LLM from the clichés found in a text ("do not use 'delve', ...").

Paste the result into a system prompt or at the end of a request. It lists the exact words and phrases
that were flagged, plus one plain rule for each structural or formatting habit that was found. It cannot
guarantee the model obeys, and models often replace a banned word with its nearest synonym, so re-check the
new text with `clichefix check`. Tested once (DeepSeek, 10 tasks, eval/antiprompt_probe.py): the clichefix score
fell from 57 to 34 because the banned things disappeared, but an independent classifier dropped only from 0.78 to
0.57 and vocabulary richness did not move. It removes what it names; it does not make text sound human.
"""

from __future__ import annotations

from .homoglyphs import fold
from .models import Match, Report

_WORD_CATEGORIES = ("lexical", "phrasal", "tonal", "fiction")
# marker id prefix or signal id -> one rule line (first matching entry wins, each rule is added once)
_RULES: tuple[tuple[str, str], ...] = (
    ("fmt-bold-", "Do not use bold for emphasis or as labels at the start of list items."),
    ("fmt-numbered-bold", "Do not use bold for emphasis or as labels at the start of list items."),
    ("fmt-emoji", "Do not use emoji in headings or as bullets."),
    ("fmt-check-cross-rocket", "Do not use emoji in headings or as bullets."),
    ("fmt-keycap", "Do not use emoji in headings or as bullets."),
    ("fmt-spaced-em-dash", "Avoid em dashes; use commas, periods or parentheses."),
    ("fmt-unspaced-em-dash", "Avoid em dashes; use commas, periods or parentheses."),
    ("fmt-horizontal-rule", "Do not separate sections with horizontal rules."),
    ("fmt-title-case-line", "Write headings in sentence case, not Title Case."),
    ("str-key-takeaways", "Do not add a 'Key takeaways' or summary block."),
    ("str-conclusion-heading", "Do not add a 'Conclusion' section that repeats what was said."),
    ("str-bottom-line-label", "Do not add a 'Bottom line' label; end when the content ends."),
    ("str-closing-remember", "Do not end with a 'remember that...' moral."),
    ("str-paragraph-morals", "Do not end paragraphs with a sentence that restates the point."),
    ("str-connector-openers", "Do not open sentences with 'Moreover', 'Furthermore', 'Additionally'."),
    ("str-triads", "Do not default to lists of exactly three items."),
    ("rep-negative-parallelism", "Avoid 'not just X, but Y' constructions."),
    ("det-question-then-answer", "Do not ask a question and answer it in the next sentence."),
    ("rhy-sentence-length", "Vary sentence length; mix short and long sentences."),
    ("div-rich-vocabulary", "Repeat plain words where a person would; do not swap in a new synonym each time."),
    ("str-disclaimer-line", "Do not add disclaimers such as 'As an AI' or 'I hope this helps'."),
    ("ton-", "Keep the tone plain; no enthusiasm, apologies or reassurance phrases."),
)


def _phrases(matches: list[Match]) -> list[str]:
    seen: dict[str, None] = {}
    for m in sorted(matches, key=lambda x: -x.weight):
        text = " ".join(fold(m.text).lower().split()).strip(" ,;:.-")  # plain letters, not the disguised ones
        # regex markers can match a whole clause: those are covered by a rule line instead
        if text and m.category in _WORD_CATEGORIES and not m.marker_id.startswith("det-") and len(text.split()) <= 5:
            seen.setdefault(text, None)
    return [w for w in seen if not any(w != o and w in o for o in seen)]  # drop 'tapestry' beside 'rich tapestry'


def build(report: Report, limit: int = 30) -> str:
    """Instruction text from a Report; empty string when there is nothing to say."""
    lines: list[str] = []
    words = _phrases(report.matches)[:limit]
    if words:
        lines.append("Do not use these words and phrases: " + ", ".join(f"'{w}'" for w in words) + ".")
    ids = [m.marker_id for m in report.matches] + [s.id for s in report.signals if s.weight > 0]
    rules: dict[str, None] = {}
    for found in ids:
        for key, rule in _RULES:
            if found == key or (key.endswith("-") and found.startswith(key)):
                rules.setdefault(rule, None)
                break
    lines.extend(rules)
    if not lines:
        return ""
    return "\n".join(["Write like a person, not a template.", *lines])


def build_general(limit: int = 40) -> str:
    """The heaviest dictionary words and phrases as a ready-to-paste block, without any text."""
    from .dictionary import load_markers

    pool = [m for m in load_markers() if m.category in ("lexical", "phrasal") and m.kind != "regex"]
    pool.sort(key=lambda m: (-m.weight, m.id))
    words = [m.pattern.lower() for m in pool][:limit]
    return ("Write like a person, not a template.\nDo not use these words and phrases: "
            + ", ".join(f"'{w}'" for w in dict.fromkeys(words)) + ".")
