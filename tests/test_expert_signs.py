"""Expert signs (TODO 11.5): measuring the tells that Russell et al. (ACL 2025) report, before any is added."""

import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import expert_signs


def test_the_names_are_found_as_whole_words():
    assert expert_signs.has_common_names("Then Emily called the office.")
    assert expert_signs.has_common_names("Sarah's plan was simple.")
    assert not expert_signs.has_common_names("Emilys and sarahs are not the names.")


def test_titles_are_counted_per_thousand_words():
    text = "Dr. Chen met Anna on Monday to review the plan today."  # 11 words, one title

    assert expert_signs.titles_per_1000(text) == pytest.approx(1000 / 11)


def test_the_title_forms_dr_prof_and_professor_all_count():
    assert expert_signs.titles_per_1000("Dr Lee, Prof. Kim and Professor Ono agreed.") > 0
    assert expert_signs.titles_per_1000("The professor agreed with the doctor.") == 0


def test_a_text_without_words_has_no_titles():
    assert expert_signs.titles_per_1000("") == 0


def test_paragraphs_whose_last_sentence_holds_a_quotation_are_counted():
    text = (
        'The mayor was sure. He said, "we should change the rules before spring."\n\n'
        'Residents disagreed. One replied, "nobody asked us about this at all."\n\n'
        "The vote is on Tuesday."
    )

    assert expert_signs.paragraphs_ending_in_quote(text) == 2


def test_a_quotation_in_the_first_sentence_is_not_at_the_end():
    text = '"We should change the rules before spring," he said. Nobody objected.'

    assert expert_signs.paragraphs_ending_in_quote(text) == 0


def test_short_quoted_words_are_not_quotations():
    assert expert_signs.paragraphs_ending_in_quote('This is a "so-called" plan.') == 0
