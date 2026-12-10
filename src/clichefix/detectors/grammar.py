"""Grammar tells measured with spaCy (optional: `pip install clichefix[nlp]`, plus a model).

Source: Reinhart et al., PNAS 2025 (grade A for direction, not for the thresholds below):
- present participial clauses: instruct-tuned models use them 2-5x more than people;
- nominalizations: 1.5-2x more;
- agentless passives: about half the human rate, so many of them is a human-style counter-signal.

The thresholds are tentative: the paper gives ratios, not cut-offs, and none has been fitted on the
eval corpus yet (plan step 4). When grammar analysis is on it replaces the regex proxy in `syntax.py`.
Off by default so scores do not depend on whether spaCy happens to be installed.
"""

from __future__ import annotations

import re
from functools import lru_cache

from ..models import Signal

DEFAULT_MODEL = "en_core_web_sm"
MIN_WORDS = 200
PARTICIPLE_LIMITS = ((12.0, 2.0), (8.0, 1.0))  # per 1000 words -> weight
NOMINALIZATION_LIMIT = 80.0  # per 1000 words
AGENTLESS_PASSIVE_LIMIT = 10.0  # per 1000 words -> human-style counter-signal
_NOM_SUFFIXES = ("tion", "sion", "ment", "ness", "ity", "ance", "ence", "ism")
_NOT_NOMINALIZATIONS = frozenset({
    "question", "station", "nation", "section", "moment", "element", "document", "department",
    "equipment", "segment", "fragment", "instrument", "experiment", "comment", "city",
    "community", "unity"})
_NOT_PARTICIPLES = frozenset({"including", "according", "regarding", "following", "during", "being"})
_PARA_SPLIT = re.compile(r"\n\s*\n")
INSTALL_HINT = ("grammar analysis needs spaCy and a model: "
                "pip install 'clichefix[nlp]' && python -m spacy download en_core_web_sm")


class GrammarUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=2)
def load_nlp(model: str = DEFAULT_MODEL):
    try:
        import spacy
    except ImportError as exc:
        raise GrammarUnavailable(INSTALL_HINT) from exc
    try:
        return spacy.load(model, disable=["ner", "lemmatizer"])
    except OSError as exc:
        raise GrammarUnavailable(f"spaCy model {model!r} is not installed. {INSTALL_HINT}") from exc


def measure(text: str, nlp) -> dict[str, float]:
    """Counts per 1000 words: participial clauses, nominalizations, agentless passives."""
    paras = [p[:100_000] for p in _PARA_SPLIT.split(text) if p.strip()]
    words = participles = noms = agentless = 0
    for doc in nlp.pipe(paras, batch_size=16):
        for tok in doc:
            if not tok.is_alpha:
                continue
            words += 1
            low = tok.lower_
            if tok.tag_ == "VBG" and tok.dep_ in ("advcl", "acl") and low not in _NOT_PARTICIPLES:
                participles += 1
            elif (tok.pos_ == "NOUN" and len(low) >= 7 and low.endswith(_NOM_SUFFIXES)
                  and low not in _NOT_NOMINALIZATIONS):
                noms += 1
            elif tok.dep_ == "nsubjpass" and not any(c.dep_ == "agent" for c in tok.head.children):
                agentless += 1
    scale = 1000 / words if words else 0.0
    return {"words": float(words), "participles": participles * scale,
            "nominalizations": noms * scale, "agentless_passives": agentless * scale}


def detect(text: str, nlp) -> list[Signal]:
    m = measure(text, nlp)
    if m["words"] < MIN_WORDS:
        return []
    out: list[Signal] = []
    for limit, weight in PARTICIPLE_LIMITS:
        if m["participles"] >= limit:
            out.append(Signal(
                id="gra-participial-clauses", category="structural", family="syntax", weight=weight,
                evidence="A", value=round(m["participles"], 2), threshold=limit,
                explanation_en="Many present participial clauses; instruction-tuned models use them "
                               "2-5x more than people. Threshold is tentative."))
            break
    if m["nominalizations"] >= NOMINALIZATION_LIMIT:
        out.append(Signal(
            id="gra-nominalizations", category="structural", family="syntax", weight=1.0,
            evidence="A", value=round(m["nominalizations"], 2), threshold=NOMINALIZATION_LIMIT,
            explanation_en="Many nominalizations (implementation, enhancement); models use them "
                           "1.5-2x more than people. Threshold is tentative."))
    if m["agentless_passives"] >= AGENTLESS_PASSIVE_LIMIT:
        out.append(Signal(
            id="gra-agentless-passives", category="human", family="human-traits", weight=-1.0,
            evidence="A", value=round(m["agentless_passives"], 2),
            threshold=AGENTLESS_PASSIVE_LIMIT,
            explanation_en="Many agentless passives: models use about half the human rate. "
                           "Threshold is tentative."))
    return out
