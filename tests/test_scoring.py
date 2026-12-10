from pathlib import Path

from clichefix import analyze
from clichefix.models import Match
from clichefix.scoring import REPEAT_CAP, repeat_multiplier, score_matches

EX = Path(__file__).parent.parent / "examples"


def test_llm_sample_scores_higher_than_human_sample():
    human = analyze((EX / "human_note.txt").read_text())
    llm = analyze((EX / "llm_sample.txt").read_text())
    assert llm.score > human.score
    assert human.label in {"clean", "light"}


def test_empty_text_scores_zero():
    assert analyze("").score == 0


def test_one_delve_in_short_text_is_not_near_100():
    assert analyze("Let's delve into it.").score < 40


def _m(marker_id, start, weight=2.0):
    return Match(marker_id=marker_id, category="lexical", family="f", start=start, end=start + 3,
                 text="x", weight=weight, explanation_en="")


def test_repeat_multiplier_shape():
    assert repeat_multiplier(1) == repeat_multiplier(2) == 1.0
    assert 1.0 < repeat_multiplier(3) < repeat_multiplier(5)
    assert repeat_multiplier(1000) == REPEAT_CAP


def test_same_marker_repeated_outscores_different_markers():
    repeated = [_m("a", i * 10) for i in range(6)]
    varied = [_m(f"m{i}", i * 10) for i in range(6)]
    assert score_matches(repeated, 1000)[0] > score_matches(varied, 1000)[0]


def test_two_hits_of_one_marker_are_not_penalised():
    assert score_matches([_m("a", 0), _m("a", 10)], 1000) == score_matches([_m("a", 0), _m("b", 10)], 1000)


def test_detector_matches_are_exempt_from_repeat_penalty():
    same = [_m("det-x", i * 10) for i in range(6)]
    assert score_matches(same, 1000)[2] == 12.0  # 6 hits * weight 2, no multiplier


def test_repeats_end_to_end():
    one = analyze("Moreover, it works. " * 1).score
    many = analyze("Moreover, it works. " * 8).score
    assert many > one
