"""Optional batch-1 logistic score. Off unless the caller asks for it.

The weights, intercept and cut are the frozen record in data/logistic.json.
A text flags only when the value is strictly above the cut. The 0-100 hand
score is unchanged.
"""

from __future__ import annotations

import json
from importlib import resources


def _read_record() -> dict:
    text = (resources.files("clichefix") / "data" / "logistic.json").read_text(encoding="utf-8")
    return json.loads(text)


# One source for the cut: the frozen record in data/logistic.json.
THRESHOLD = float(_read_record()["threshold"])


def load_logistic() -> dict:
    data = _read_record()
    if float(data["threshold"]) != THRESHOLD or len(data["weights"]) != 37:
        raise ValueError("logistic.json does not match the frozen batch-1 record")
    return data


def logistic_value(report) -> float:
    """Intercept plus each frozen weight times that feature. A missing feature is 0."""
    data = load_logistic()
    total = float(data["intercept"])
    categories = report.category_scores
    contributions = report.contributions
    for name, weight in data["weights"].items():
        if name.startswith("category/"):
            total += float(weight) * float(categories.get(name.split("/", 1)[1], 0.0))
        else:
            total += float(weight) * float(contributions.get(name, 0.0))
    return total


def logistic_flag(value: float, threshold: float = THRESHOLD) -> bool:
    return value > threshold


def logistic_line(value: float, threshold: float = THRESHOLD) -> str:
    """The sentence the reports print. The web page uses the same words."""
    flag = "flagged" if logistic_flag(value, threshold) else "not flagged"
    return (f"Alternative score (logistic): {value:.4f}, {flag} at cut {threshold:.4f}. "
            "Frozen batch-1 model over the same features; it does not change the main score.")
