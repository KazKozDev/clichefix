"""Typical-answer probe: how far is a text from what a model would write on the same task? No model needed here."""

import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import typical_answer_probe as tap
from evallib import Doc


def _doc(name: str, label: str, split: str, genre: str = "social") -> Doc:
    return Doc(file=name, label=label, genre=genre, split=split, text=f"text {name}")


def test_cosine_of_parallel_vectors_is_one_and_of_orthogonal_is_zero():
    assert tap.cosine([1.0, 2.0], [2.0, 4.0]) == pytest.approx(1.0)
    assert tap.cosine([1.0, 0.0], [0.0, 3.0]) == pytest.approx(0.0)


def test_cosine_of_a_zero_vector_is_zero_not_an_error():
    assert tap.cosine([0.0, 0.0], [1.0, 1.0]) == 0.0


def test_similarity_to_references_gives_the_mean_and_the_best_match():
    refs = [[1.0, 0.0], [0.0, 1.0]]

    mean, best = tap.similarity_to_references([1.0, 0.0], refs)

    assert mean == pytest.approx(0.5)
    assert best == pytest.approx(1.0)


def test_similarity_to_no_references_is_an_error():
    with pytest.raises(ValueError):
        tap.similarity_to_references([1.0], [])


def test_the_sample_takes_the_same_number_from_each_label_and_split():
    docs = [_doc(f"h{i}", "human", "dev") for i in range(10)] + [_doc(f"m{i}", "llm", "dev") for i in range(10)] \
        + [_doc(f"H{i}", "human", "holdout") for i in range(10)] + [_doc(f"M{i}", "llm", "holdout") for i in range(10)]

    picked = tap.pick_sample(docs, per_cell=3, seed=1)

    cells = {(d.split, d.label) for d in picked}
    assert len(picked) == 12 and len(cells) == 4
    assert all(sum(1 for d in picked if (d.split, d.label) == c) == 3 for c in cells)


def test_a_small_cell_gives_all_it_has():
    docs = [_doc("a", "human", "holdout"), _doc("b", "human", "holdout")]

    assert len(tap.pick_sample(docs, per_cell=5, seed=1)) == 2


def test_the_sample_is_the_same_for_the_same_seed_and_differs_for_another():
    docs = [_doc(f"h{i}", "human", "dev") for i in range(30)]

    assert [d.file for d in tap.pick_sample(docs, 5, seed=1)] == [d.file for d in tap.pick_sample(docs, 5, seed=1)]
    assert [d.file for d in tap.pick_sample(docs, 5, seed=1)] != [d.file for d in tap.pick_sample(docs, 5, seed=2)]


def test_the_task_is_asked_from_the_text_and_cleaned():
    asked = []

    def ask(prompt: str) -> str:
        asked.append(prompt)
        return '  "Write a blog post about learning to cook."  \n'

    assert tap.derive_task("some human text", ask) == "Write a blog post about learning to cook."
    assert "some human text" in asked[0]


def test_an_empty_task_is_an_error():
    with pytest.raises(ValueError):
        tap.derive_task("text", lambda prompt: "   ")


def test_references_are_asked_once_per_copy_with_the_task():
    seen = []

    def ask(prompt: str) -> str:
        seen.append(prompt)
        return f"answer {len(seen)}"

    out = tap.reference_answers("Write about salt.", 2, ask)

    assert out == ["answer 1", "answer 2"]
    assert all("Write about salt." in p for p in seen)
