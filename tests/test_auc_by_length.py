"""Binning and AUC helpers for eval/auc_by_length.py. No models, no corpus reads."""

import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

from auc_by_length import bin_for
from evallib import auc


@pytest.mark.parametrize(("words", "expected"), [
    (0, "<300"), (150, "<300"), (299, "<300"),
    (300, "300-450"), (375, "300-450"), (450, "300-450"),
    (451, ">450"), (1200, ">450"),
])
def test_bin_edges(words, expected):
    assert bin_for(words) == expected


def test_auc_perfect_separation_is_one():
    assert auc([0.9, 0.8], [0.1, 0.2]) == 1.0


def test_auc_reversed_is_zero():
    assert auc([0.1, 0.2], [0.9, 0.8]) == 0.0


def test_auc_coin_flip_is_half():
    assert auc([0.5], [0.5]) == 0.5


def test_auc_empty_side_is_none():
    assert auc([], [0.1]) is None
    assert auc([0.9], []) is None
