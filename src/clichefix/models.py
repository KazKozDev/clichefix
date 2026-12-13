"""Plain data types shared by the whole package."""

from __future__ import annotations

from dataclasses import dataclass, field

CATEGORIES = ("lexical", "phrasal", "structural", "format", "tonal", "fiction")
EVIDENCE = ("A", "B", "C", "D")  # A measured, B vendor data, C editor consensus, D from memory


@dataclass(frozen=True)
class Marker:
    id: str
    category: str
    family: str  # groups markers that share an explanation; not used in scoring
    kind: str  # "word" | "phrase" | "regex"
    pattern: str
    weight: int  # 1..5
    evidence: str  # A | B | C | D
    example: str
    explanation_en: str
    suggestion: str | None = None
    era: tuple[str, ...] = ()  # e.g. ("gpt4", "gpt4o"); empty = any
    added: str | None = None  # ISO date the marker entered the dictionary
    exclude: tuple[str, ...] = ()  # legitimate contexts that contain the marker (e.g. "robust standard errors")


@dataclass(frozen=True)
class Match:
    marker_id: str
    category: str
    family: str
    start: int
    end: int
    text: str
    weight: float
    explanation_en: str
    suggestion: str | None = None


@dataclass(frozen=True)
class Signal:
    """A whole-text finding with no single span (e.g. even sentence rhythm).

    weight > 0 raises the score, weight < 0 is a human-style counter-signal.
    """
    id: str
    category: str
    family: str
    weight: float
    evidence: str  # A | B | C | D
    value: float  # measured value
    threshold: float  # value that triggered the signal
    explanation_en: str


@dataclass
class Report:
    score: int  # 0..100
    label: str  # clean | light | noticeable | strong
    words: int
    matches: list[Match] = field(default_factory=list)
    signals: list[Signal] = field(default_factory=list)
    category_scores: dict[str, float] = field(default_factory=dict)
    density_per_1000: float = 0.0
    mode: str = "general"  # the mode actually used (what `auto` resolved to)
    mode_detected: bool = False  # True when `mode="auto"` chose it
    ai_likelihood: float | None = None  # optional classifier estimate 0..1; NOT part of the score
    classifier_model: str | None = None
    predictability: float | None = None  # optional Binoculars score (low = model-like); NOT part of the score
    predictability_models: str | None = None  # "observer + performer" that produced it
    contributions: dict[str, float] = field(default_factory=dict)  # marker / signal id -> weighted hits per 1000 words
    warnings: list[str] = field(default_factory=list)  # e.g. a text too short for a reliable score
    dictionary_version: str = ""
    score_name: str = "hand"  # hand (0-100) or logistic (frozen batch-1 dot product)
    logistic_score: float | None = None  # set only when score_name is logistic
    logistic_cut: float | None = None
