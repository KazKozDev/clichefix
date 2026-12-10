"""Text modes: per-category weight multipliers (data/modes.yaml)."""

from __future__ import annotations

import re
from dataclasses import replace
from importlib import resources

import yaml


def load_modes() -> dict[str, dict[str, float]]:
    text = (resources.files("clichefix") / "data" / "modes.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def apply_mode(items: list, mode: str) -> list:
    """Scale `weight` of matches or signals by the mode's per-category multiplier."""
    modes = load_modes()
    if mode not in modes:
        raise ValueError(f"unknown mode {mode!r}; choose from {sorted(modes)}")
    mult = modes[mode]
    return [replace(m, weight=m.weight * mult.get(m.category, 1.0)) for m in items]


# ---------------------------------------------------------------- automatic mode
AUTO = "auto"
_HEADING = re.compile(r"^#{1,6}\s+\S", re.MULTILINE)
_FENCE = re.compile(r"^\s*```", re.MULTILINE)
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$", re.MULTILINE)
_INLINE_CODE = re.compile(r"`[^`\n]+`")
_COMMAND = re.compile(r"^\s*(?:\$|>>>)\s+\S", re.MULTILINE)
_SALUTATION = re.compile(r"^\s*(?:dear|hi|hello|hey)\s+[A-Za-z]+[,!]?\s*$", re.IGNORECASE | re.MULTILINE)
_SIGN_OFF = re.compile(r"^\s*(?:best regards|kind regards|warm regards|regards|sincerely|best|thanks|"
                       r"thank you|cheers),?\s*$", re.IGNORECASE | re.MULTILINE)
_HEADER = re.compile(r"^\s*(?:subject|to|from|re|cc):\s+\S", re.IGNORECASE | re.MULTILINE)
_BUSINESS_TERMS = re.compile(
    r"\b(?:attached|please find|per our|stakeholders?|deadline|invoice|kpis?|quarterly|q[1-4]|"
    r"customers?|shipment|proposal|budget|deliverables?)\b", re.IGNORECASE)
_SPEECH_VERB = re.compile(r"\b(?:said|asked|replied|whispered|shouted|murmured|muttered|answered|"
                          r"snapped|sighed)\b", re.IGNORECASE)
_SPOKEN_PARA = re.compile(r"^\s*[\"“][^\n]{3,}[\"”]", re.MULTILINE)
_NARRATIVE_PRONOUN = re.compile(r"\b(?:he|she|they|him|her|his|hers)\b", re.IGNORECASE)
_HASHTAG = re.compile(r"(?<!\w)#[A-Za-z]\w+")
_MENTION = re.compile(r"(?<!\w)@\w{2,}")
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
_WORD = re.compile(r"[A-Za-z0-9'’-]+")
_DOC_SUFFIXES = (".md", ".rst", ".adoc", ".txt.md")


def mode_scores(text: str, filename: str | None = None) -> dict[str, float]:
    """Evidence for each mode from surface features; `general` is what remains."""
    words = len(_WORD.findall(text)) or 1
    fences = len(_FENCE.findall(text)) // 2
    commands = len(_COMMAND.findall(text))
    tables = len(_TABLE_ROW.findall(text))
    inline = len(_INLINE_CODE.findall(text))
    docs = fences * 3 + commands * 2 + len(_HEADING.findall(text)) * 1.5 + tables + inline * 0.7
    if filename and filename.lower().endswith(_DOC_SUFFIXES):
        docs += 1
    technical = fences >= 1 or inline >= 3 or tables >= 2 or commands >= 1
    business = (3 * bool(_SALUTATION.search(text)) + 3 * bool(_SIGN_OFF.search(text))
                + 3 * bool(_HEADER.search(text))
                + min(len({m.lower() for m in _BUSINESS_TERMS.findall(text)}), 4))
    speech = len(_SPEECH_VERB.findall(text)) + 0.5 * len(_SPOKEN_PARA.findall(text))
    pronouns = len(_NARRATIVE_PRONOUN.findall(text)) / words
    fiction = speech if pronouns >= 0.01 else 0.0
    exclaims = text.count("!")
    social = (len(_HASHTAG.findall(text)) + len(_MENTION.findall(text))
              + 0.5 * len(_EMOJI.findall(text)) + (2 if words < 150 and exclaims >= 3 else 0))  # alone below the bar: chat replies shout too
    return {"docs": docs if technical else 0.0, "business": business, "fiction": fiction,
            "social": social}


_THRESHOLDS = {"docs": 4.0, "business": 4.0, "fiction": 4.0, "social": 3.0}


def detect_mode(text: str, filename: str | None = None) -> str:
    """Guess the text type: docs, business, fiction, social, or general when nothing stands out.

    Surface cues only (code and Markdown structure, email salutations and sign-offs, dialogue,
    hashtags and emoji). Tentative until checked on the eval corpus; when it matters, set the mode.
    """
    scores = mode_scores(text, filename)
    for mode in ("docs", "business", "fiction", "social"):  # first that clears its bar wins
        if scores[mode] >= _THRESHOLDS[mode]:
            return mode
    return "general"
