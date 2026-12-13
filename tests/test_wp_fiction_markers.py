"""Fiction marker mining on wp_dev (pure functions only; no corpus, no analyze)."""

import sys
from pathlib import Path

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))


import wp_fiction_markers as wfm


def test_tokenize_lowercases_and_breaks_on_numbers():
    assert wfm.tokenize("Mara ran 2 miles, then STOPPED.") == [
        "mara", "ran", "\x00", "miles", "then", "stopped"]


def test_ngrams_skip_number_barriers():
    assert wfm.ngrams(["a", "b", "\x00", "c"], 2) == [("a", "b")]


def test_sentence_openers_take_first_two_words():
    assert wfm.openers("Mara ran away.  She never looked back!") == [
        ("mara", "ran"), ("she", "never")]


def test_closer_trigram_needs_three_tokens():
    assert wfm.closer_trigram("She packed a bag and left the house quietly.") == (
        "the", "house", "quietly")
    assert wfm.closer_trigram("Go now.") is None


def test_closer_opener_takes_last_sentence_start():
    assert wfm.closer_opener("First things first. She left at dawn.") == ("she", "left")


def test_punctuation_counts():
    feats = wfm.features("Wait — really? Yes; no... Stop!")
    assert feats["p:emdash"] == 1 and feats["p:semicolon"] == 1
    assert feats["p:ellipsis"] == 1 and feats["p:exclaim"] == 1 and feats["p:question"] == 1


def test_dialogue_counts_quotes_and_tags():
    feats = wfm.features('"Go," she said. "Now," he asked.')
    assert feats["d:quoted"] == 2 and feats["d:said"] == 1 and feats["d:asked"] == 1


def test_names_skip_sentence_starts():
    feats = wfm.features("Mara left. Then Jon arrived with Elara.")
    assert feats.get("n:names", 0) >= 2


def test_seeded_sensory_phrases_are_found():
    feats = wfm.features("The air was thick with smoke. A smile tugged at her lips.")
    assert feats.get("s:the air was thick with", 0) == 1
    assert feats.get("s:a smile tugged at", 0) == 1


def test_rate_and_keep_rule():
    assert wfm.rate(10, 1000) == 10.0
    assert wfm.keep(0.02, 0.20, 0.08, 0.5) is True   # 8% model, 2% human
    assert wfm.keep(0.04, 0.20, 0.08, 0.5) is False  # human too common
    assert wfm.keep(0.01, 0.05, 0.08, 0.5) is False  # model too rare
    assert wfm.keep(0.0, 0.0, 0.08, 0.5) is False    # never fires


def test_rescore_adds_mode_scaled_fiction_hits():
    assert wfm.rescore([], 500, [], "fiction", {"x": 2}) == 29
    assert wfm.rescore([], 500, [], "general", {"x": 2}) == 7


def test_is_flagged_uses_fiction_cutoff():
    assert wfm.is_flagged(29, "fiction") is True
    assert wfm.is_flagged(28, "fiction") is False
    assert wfm.is_flagged(39, "general") is False
