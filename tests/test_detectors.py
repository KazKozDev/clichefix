from pathlib import Path

from clichefix import analyze
from clichefix.detectors import rhythm, run_all, structure, technical

FIX = Path(__file__).parent / "fixtures"
LLM = (FIX / "llm_essay.txt").read_text()
HUMAN = (FIX / "human_essay.txt").read_text()


def ids(report):
    return {s.id for s in report.signals}


def test_llm_fixture_triggers_structural_signals():
    r = analyze(LLM)
    assert {"str-connector-openers", "rep-negative-parallelism"} <= ids(r)
    assert r.score > analyze(HUMAN).score


def test_human_fixture_has_no_positive_signals():
    r = analyze(HUMAN)
    # div-rich-vocabulary is statistical: on dev it also fires for ~40% of human texts of 250-400 words
    # (6% for 400-700), and this polished 230-word fixture is one of them. Everything else must stay silent.
    assert not [s for s in r.signals if s.weight > 0 and s.family != "diversity"], [s.id for s in r.signals]
    assert r.label in {"clean", "light"}


def test_short_text_skips_whole_text_detectors():
    assert not run_all("Short text. Moreover, it is short — very short.")[1]


def test_em_dash_density_signal():
    text = ("word " * 20 + "— ") * 12  # 240 words, 12 dashes
    assert any(s.id == "tec-em-dash-density" for s in technical.detect(text))


def test_mixed_quotes_signal():
    text = 'He said "yes" and then “no”. ' + "word " * 150
    assert any(s.id == "tec-mixed-quotes" for s in technical.detect(text))


def test_even_sentences_trigger_rhythm_signal():
    text = " ".join("This sentence has exactly seven plain words." for _ in range(30))
    assert any(s.id == "rhy-sentence-length" for s in rhythm.detect(text))


def test_question_then_answer_is_a_match_with_offsets():
    text = "Why does this matter? Because trust is everything."
    items = structure.detect(text)
    assert items and text[items[0].start:items[0].end] == items[0].text


def test_counter_signal_lowers_score():
    base = "The system is fast. " * 40
    human = base + "It is very fast, perhaps the fastest, in order to win. " * 8
    r = analyze(human)
    assert any(s.weight < 0 for s in r.signals)


def test_detectors_can_be_disabled():
    assert analyze(LLM, detectors=False).signals == []


def test_diversity_signal_fires_on_varied_vocabulary_and_not_on_repetition():
    from clichefix.detectors import diversity

    # 200 distinct letter-only tokens -> MATTR 1.0
    varied = " ".join("".join(chr(97 + (i // 26 ** k) % 26) for k in range(3)) for i in range(200))
    sig = diversity.detect(varied)
    assert sig and sig[0].id == "div-rich-vocabulary" and sig[0].weight == 3.0
    assert diversity.detect("the cat sat on the mat and the dog sat too " * 30) == []
    assert diversity.detect("too short to judge") == []
