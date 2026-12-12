"""Binoculars (TODO 11.2): the score formula and the rank sum used to combine detectors. No model needed."""

import math
import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import evallib
import perplexity

torch = pytest.importorskip("torch")


def test_one_position_matches_the_formula_by_hand():
    # observer: p = (0.8, 0.2); performer: p = (0.5, 0.5); the text has token 0
    observer = torch.log(torch.tensor([[0.8, 0.2]]))
    performer = torch.log(torch.tensor([[0.5, 0.5]]))

    log_ppl, cross = perplexity.binoculars_terms(observer, performer, torch.tensor([0]))

    assert log_ppl == pytest.approx(-math.log(0.8))
    assert cross == pytest.approx(-(0.5 * math.log(0.8) + 0.5 * math.log(0.2)))


def test_same_uniform_models_give_score_one():
    logits = torch.zeros(6, 50)
    targets = torch.arange(6)

    log_ppl, cross = perplexity.binoculars_terms(logits, logits, targets)

    assert log_ppl == pytest.approx(math.log(50))
    assert cross == pytest.approx(math.log(50))
    assert perplexity.binoculars_score(log_ppl, cross) == pytest.approx(1.0)


def test_terms_are_means_over_positions():
    observer = torch.log(torch.tensor([[0.9, 0.1], [0.5, 0.5]]))
    performer = observer.clone()

    log_ppl, _ = perplexity.binoculars_terms(observer, performer, torch.tensor([0, 1]))

    assert log_ppl == pytest.approx((-math.log(0.9) - math.log(0.5)) / 2)


def test_a_text_the_observer_expects_scores_lower_than_a_surprising_one():
    performer = torch.log(torch.tensor([[0.5, 0.5]] * 4))
    observer = torch.log(torch.tensor([[0.9, 0.1]] * 4))
    expected = perplexity.binoculars_terms(observer, performer, torch.zeros(4, dtype=torch.long))
    surprising = perplexity.binoculars_terms(observer, performer, torch.ones(4, dtype=torch.long))

    assert perplexity.binoculars_score(*expected) < perplexity.binoculars_score(*surprising)


def test_zero_cross_perplexity_is_rejected():
    with pytest.raises(ValueError, match="cross"):
        perplexity.binoculars_score(1.0, 0.0)


def test_rank_sum_adds_average_ranks_and_ties_share_a_rank():
    # ranks of a: 1, 2.5, 2.5, 4; ranks of b: 4, 3, 2, 1
    total = evallib.rank_sum([1.0, 2.0, 2.0, 3.0], [9.0, 5.0, 4.0, 1.0])

    assert total == [5.0, 5.5, 4.5, 5.0]


def test_rank_sum_needs_lists_of_equal_length():
    with pytest.raises(ValueError, match="length"):
        evallib.rank_sum([1.0], [1.0, 2.0])
