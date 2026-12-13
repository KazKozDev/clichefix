import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import academic_detect as ad

EMPTY = {"citation": 0, "number": 0, "latinate": 0.0, "we": 0, "section": 0, "hedge": 0}


def test_citations_are_et_al_author_year_and_numeric_brackets():
    assert ad.cue_counts("See Smith et al. on this.")["citation"] == 1
    assert ad.cue_counts("See (Jones, 2019) on this.")["citation"] == 1
    assert ad.cue_counts("See [12] and [1, 2].")["citation"] == 2
    both = ad.cue_counts("See (Thompson et al., 2004).")
    assert both["citation"] == 2
    assert ad.cue_counts("See [here](https://example.com).")["citation"] == 0


def test_numbers_are_units_percents_and_p_values():
    text = "The dose was 5 mm and 10 %, with p < 0.05."
    assert ad.cue_counts(text)["number"] == 3
    assert ad.cue_counts("Only 12 people came.")["number"] == 0


def test_we_method_section_words_and_hedges():
    assert ad.cue_counts("Then we measured it.")["we"] == 1
    assert ad.cue_counts("Then we walked home.")["we"] == 0
    cues = ad.cue_counts("Introduction. The results may suggest a link.")
    assert cues["section"] == 2
    assert cues["hedge"] == 2
    assert ad.cue_counts("Results. Results again.")["section"] == 1


def test_latinate_rate_uses_the_science_list():
    rich = ad.cue_counts("The protein gene hypothesis was significant today.")
    plain = ad.cue_counts("The dog walked home under the rain today.")
    assert rich["latinate"] > plain["latinate"]
    assert plain["latinate"] == 0


def test_points_match_the_dev_weights():
    two_cites = {**EMPTY, "citation": 2}
    thin = {**EMPTY, "latinate": 23}
    thick = {**EMPTY, "latinate": 24}
    bare = {**EMPTY, "latinate": 10, "section": 1}
    shy = {**EMPTY, "latinate": 9.9, "section": 1, "hedge": 2}
    one_hedge = {**EMPTY, "latinate": 10, "hedge": 1}
    assert ad.points(two_cites) >= ad.THRESHOLD
    assert ad.points(thin) < ad.THRESHOLD
    assert ad.points(thick) >= ad.THRESHOLD
    assert ad.points(bare) >= ad.THRESHOLD
    assert ad.points(shy) < ad.THRESHOLD
    assert ad.points(one_hedge) < ad.THRESHOLD
    assert ad.points(EMPTY) == 0


def test_detector_reads_the_text_not_a_folder():
    paper = "See (Thompson et al., 2004) and also [12]."
    walk = "The dog walked home. We talked about dinner."
    assert ad.is_academic(paper) is True
    assert ad.is_academic(walk) is False


def test_detector_gate_and_false_labels_by_genre():
    assert ad.detector_passes(45, 50, 45, 50, 3) is True
    assert ad.detector_passes(44, 50, 50, 50, 0) is False
    assert ad.detector_passes(50, 50, 45, 50, 4) is False
    assert ad.detector_passes(45, 49, 45, 50, 0) is False
    total, by = ad.false_academic([("business", True), ("fiction", False), ("social", True)])
    assert total == 2
    assert by == {"business": 1, "social": 1}


def test_cut_follows_this_detector():
    rows = [
        ("human", False, 45, 10, "general"),
        ("human", True, 60, 10, "general"),
        ("llm", True, 80, 80, "general"),
        ("human", False, 30, 30, "fiction"),
    ]
    assert ad.flag_rows(rows, 70, False) == (2, 3, 1, 1)
    assert ad.flag_rows(rows, 50, False) == (3, 3, 1, 1)
    assert ad.flag_rows(rows, 50, True) == (2, 3, 1, 1)


def test_holdout_refuses_without_a_frozen_cut():
    with pytest.raises(SystemExit, match="refusing"):
        ad.require_cut(None, False)
    with pytest.raises(SystemExit, match="refusing"):
        ad.require_cut(40, True)
    assert ad.require_cut(41, False) == 41
    assert ad.require_cut(70, True) == 70
