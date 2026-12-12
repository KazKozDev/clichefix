"""Originality probe (TODO 11.6b): simple counts of how concrete or generic a text is. No model needed."""

import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import originality_probe as op


def test_numbers_are_counted_per_hundred_words():
    # nine words, three of them numbers
    assert op.number_rate("In 2023 we sold 150 units and 20 more") == pytest.approx(100 * 3 / 9)


def test_names_are_capitalised_words_inside_a_sentence():
    # seven words; We opens the sentence and does not count, the three names do
    assert op.name_rate("We met Anna and Boris in Lisbon.") == pytest.approx(100 * 3 / 7)


def test_dates_percentages_and_money_count_as_detail():
    # six words: 15% and March and 2023 are details
    assert op.detail_rate("Sales rose 15% in March 2023.") == pytest.approx(100 * 3 / 6)
    assert op.detail_rate("Sales rose a lot last season.") == 0


def test_vague_words_are_counted():
    # seven words, four vague ones
    assert op.vague_rate("There are various factors and several aspects.") == pytest.approx(100 * 4 / 7)


def test_hedges_are_counted():
    # eight words: may, often, might
    assert op.hedge_rate("It may often help, but it might not.") == pytest.approx(100 * 3 / 8)


def test_first_person_words_are_counted():
    # six words: I, my, us
    assert op.first_person_rate("I think my plan helps us") == pytest.approx(100 * 3 / 6)


def test_a_sentence_that_restates_an_earlier_one_is_counted():
    text = ("The committee reviewed the budget proposal carefully. "
            "The committee carefully reviewed the proposal budget. "
            "Lisbon has hills.")

    # the third sentence is too short to judge; of the other two, the second restates the first
    assert op.restating_share(text) == pytest.approx(0.5)


def test_different_sentences_do_not_restate_each_other():
    text = ("The committee reviewed the budget proposal carefully. "
            "Nobody noticed that the printer was broken again.")

    assert op.restating_share(text) == 0


def test_an_empty_text_gives_zero_everywhere():
    for feature in (op.number_rate, op.name_rate, op.detail_rate, op.vague_rate, op.hedge_rate,
                    op.first_person_rate, op.restating_share):
        assert feature("") == 0
