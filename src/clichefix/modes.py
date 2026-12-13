"""Text modes: per-category weight multipliers (data/modes.yaml)."""

from __future__ import annotations

import re
from dataclasses import replace
from importlib import resources

import yaml


def load_modes() -> dict[str, dict]:
    text = (resources.files("clichefix") / "data" / "modes.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def apply_mode(items: list, mode: str) -> list:
    """Scale `weight` of matches or signals by the mode's per-category multiplier."""
    modes = load_modes()
    if mode not in modes:
        raise ValueError(f"unknown mode {mode!r}; choose from {sorted(modes)}")
    mult = modes[mode]
    return [replace(m, weight=m.weight * mult.get(m.category, 1.0)) for m in items]


def apply_academic(matches: list, signals: list, mode: str) -> tuple[list, list]:
    """Academic-only drops from modes.yaml. Other modes are returned unchanged."""
    spec = load_modes().get(mode) or {}
    pmin = spec.get("participial_min")
    rmin = spec.get("richness_min")
    raw = spec.get("drop")
    drop = {raw} if isinstance(raw, str) else set(raw or ())
    if pmin is None and rmin is None and not drop:
        return matches, signals
    if drop:
        matches = [m for m in matches if m.marker_id not in drop]
    kept = []
    for sig in signals:
        if sig.id == "syn-participial-clauses" and pmin is not None and sig.value < pmin:
            continue
        if sig.id == "div-rich-vocabulary" and rmin is not None and sig.value < rmin:
            continue
        kept.append(sig)
    return matches, kept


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

# Measured academic detector (eval/academic_detect.py). A text is academic at 6 points.
# Citations are 3 each, capped at 6. The science-list rate is 1 point per 4 words per
# 1,000, capped at 6. One companion adds 4, and only when that rate is at least 10
# per 1,000. Companions do not stack.
THRESHOLD = 6
SCIENCE = frozenset({
    "hypothesis", "significant", "dataset", "regression", "correlation", "protein",
    "clinical", "experiment", "analysis", "observed", "measured", "treatment",
    "variable", "statistical", "median", "confidence", "coefficient", "genome",
    "gene", "species", "population", "variance", "randomized", "placebo", "cohort",
    "assay", "enzyme", "receptor", "antibody", "vaccine", "pathogen", "bacteria",
    "virus", "microbial", "salinity", "physiology", "metabolism", "genotype",
    "phenotype", "patients", "participants", "subjects", "methodology",
    "statistically", "cells", "cell", "study", "studies", "research", "results",
    "methods",
})
_BRACKET = re.compile(r"\[(?:\d{1,3})(?:\s*[,;–—\-]\s*\d{1,3})*\]")
_ET_AL = re.compile(r"\bet al\.?", re.IGNORECASE)
_YEAR = re.compile(
    r"\([A-Z][A-Za-z'`-]+(?:\s+et\s+al\.?)?(?:\s+(?:and|&)\s+[A-Z][A-Za-z'`-]+)?,"
    r"\s*(?:19|20)\d{2}",
)
_PVALUE = re.compile(r"\bp\s*[<=>]\s*\.?\d|\bp-?\s*values?\b", re.IGNORECASE)
_PERCENT = re.compile(r"\b\d+(?:\.\d+)?\s*(?:%|per\s*cent|percent\b)", re.IGNORECASE)
_UNIT = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|kg|mm|cm|km|ml|μl|ul|μg|ug|hz|khz|°c|bp|kcal|ds)\b",
    re.IGNORECASE,
)
_WE = re.compile(
    r"\bwe\s+(?:found|find|measured|measure|propose|proposed|observed|observe|"
    r"analysed|analyzed|analyse|analyze|examined|examine|compared|compare|"
    r"tested|test|estimated|estimate|concluded|conclude|investigated|investigate|"
    r"assessed|assess|evaluated|evaluate|demonstrated|demonstrate|showed|show|"
    r"reported|report)\b",
    re.IGNORECASE,
)
_SECTION = re.compile(r"\b(?:introduction|methods|results|discussion|abstract)\b", re.IGNORECASE)
_HEDGE = re.compile(r"\b(?:suggests?|may|might|indicates?|appears?|likely)\b", re.IGNORECASE)
_SCI_WORD = re.compile(r"[A-Za-z']+")


def cue_counts(text: str) -> dict[str, float]:
    """Six cues. Latinate is the science-list count per 1,000 words."""
    words = [w.lower() for w in _SCI_WORD.findall(text)]
    return {
        "citation": len(_BRACKET.findall(text)) + len(_ET_AL.findall(text)) + len(_YEAR.findall(text)),
        "number": len(_PVALUE.findall(text)) + len(_PERCENT.findall(text)) + len(_UNIT.findall(text)),
        "latinate": sum(w in SCIENCE for w in words) * 1000 / max(len(words), 1),
        "we": len(_WE.findall(text)),
        "section": len({m.lower() for m in _SECTION.findall(text)}),
        "hedge": len(_HEDGE.findall(text)),
    }


def points(counts: dict[str, float]) -> int:
    """Integer score from the dev weights. Companions do not stack."""
    total = min(6, int(counts["citation"]) * 3)
    total += min(6, int(counts["latinate"] // 4))
    companion = (counts["section"] >= 1 or counts["hedge"] >= 2
                 or counts["we"] >= 1 or counts["number"] >= 1)
    if counts["latinate"] >= 10 and companion:
        total += 4
    return total


def is_academic(text: str, threshold: int = THRESHOLD) -> bool:
    return points(cue_counts(text)) >= threshold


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
    """Guess the text type: academic, docs, business, fiction, social, or general.

    Academic is the measured cue rule (citations, the science-word list, one companion) and
    wins when it clears 6 points, including over a docs-like surface. The other modes are
    surface cues (code and Markdown, salutations, dialogue, hashtags). When it matters, set the mode.
    """
    if is_academic(text):
        return "academic"
    scores = mode_scores(text, filename)
    for mode in ("docs", "business", "fiction", "social"):  # first that clears its bar wins
        if scores[mode] >= _THRESHOLDS[mode]:
            return mode
    return "general"
