"""Elevate-the-language check (TODO 11.4): does asking a model to polish a text hide it from the detectors?"""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import elevate_check


def docs():
    out = []
    for model in ("claude", "gpt", "gemini"):
        for i in range(6):
            out.append(SimpleNamespace(label="llm", model=model, file=f"llm/{model}-{i}.txt", genre="business", text="x"))
    out.append(SimpleNamespace(label="human", model="", file="human/a.txt", genre="business", text="x"))
    return out


def test_pick_texts_takes_only_model_texts_spread_over_the_models():
    picked = elevate_check.pick_texts(docs(), 6, seed=1)

    assert len(picked) == 6
    assert {d.label for d in picked} == {"llm"}
    assert {d.model for d in picked} == {"claude", "gpt", "gemini"}
    assert sum(d.model == "claude" for d in picked) == 2


def test_pick_texts_is_deterministic():
    first = [d.file for d in elevate_check.pick_texts(docs(), 6, seed=1)]
    again = [d.file for d in elevate_check.pick_texts(docs(), 6, seed=1)]

    assert first == again


def test_elevate_sends_the_instruction_with_the_text_and_returns_the_answer():
    seen = []

    def ask(prompt):
        seen.append(prompt)
        return "  A loftier text.  "

    out = elevate_check.elevate("The plain text.", ask)

    assert out == "A loftier text."
    assert "The plain text." in seen[0]
    assert "literary" in seen[0].lower()


def test_elevate_rejects_an_empty_answer():
    with pytest.raises(ValueError, match="empty"):
        elevate_check.elevate("Some text.", lambda _prompt: "   ")


def test_detection_table_counts_texts_above_the_human_cut_before_and_after():
    # model-like = higher value; the human cut at 5% of 20 texts is the 2nd highest human value (19)
    human = {"clichefix": [float(v) for v in range(1, 21)]}
    before = {"clichefix": [50.0, 40.0, 30.0, 10.0]}
    after = {"clichefix": [50.0, 5.0, 3.0, 2.0]}

    row = elevate_check.detection_table(human, before, after, fpr=0.05, signs={"clichefix": 1})["clichefix"]

    assert row.cut == 19.0
    assert row.before_rate == 0.75
    assert row.after_rate == 0.25
    assert row.before_mean == pytest.approx(32.5)
    assert row.after_mean == pytest.approx(15.0)


def test_detection_table_flips_the_direction_for_statistics_where_low_means_model():
    human = {"binoculars": [0.9 + 0.001 * i for i in range(20)]}
    before = {"binoculars": [0.5, 0.6]}  # far below the human values: model-like
    after = {"binoculars": [0.95, 0.96]}  # now inside the human range

    row = elevate_check.detection_table(human, before, after, fpr=0.05, signs={"binoculars": -1})["binoculars"]

    assert row.before_rate == 1.0
    assert row.after_rate == 0.0
