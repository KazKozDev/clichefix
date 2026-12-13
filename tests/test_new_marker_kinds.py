import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import new_marker_kinds as kinds

ROOT = Path(__file__).resolve().parents[1]


def test_tokens_keep_words_and_block_on_numbers():
    assert kinds.tokens("He took a deep breath.") == ["he", "took", "a", "deep", "breath"]
    assert kinds.tokens("Took 3 deep breaths") == ["took", "\x00", "deep", "breaths"]
    assert kinds.tokens("don\u2019t stop") == ["don't", "stop"]
    assert kinds.word_count(kinds.tokens("Took 3 deep breaths")) == 3


def test_ngram_hits_are_consecutive_letter_words():
    wanted = {("took", "deep"), ("took", "deep", "breath"), ("deep", "breath")}
    words = kinds.tokens("He took a deep breath and took deep breath.")
    hits = kinds.ngram_hits(words, wanted)
    assert hits == {"slop:deep breath": 2, "slop:took deep": 1, "slop:took deep breath": 1}
    blocked = kinds.ngram_hits(kinds.tokens("He took 3 deep breaths."), wanted)
    assert "slop:took deep" not in blocked
    assert kinds.ngram_hits(kinds.tokens("took deep"), wanted)["slop:took deep"] == 1


def test_rate_and_keep_use_per_thousand_words():
    assert kinds.rate(2, 1000) == 2
    assert kinds.rate(1, 0) == 0
    assert kinds.kept(1.0, 1.0, 1) is True
    assert kinds.kept(1.0, 1.0, 2) is False
    assert kinds.kept(1.0, 2.0, 2) is True
    assert kinds.kept(1.0, 3.0, 3) is True
    assert kinds.kept(2.0, 1.0, 1) is False
    assert kinds.kept(0.0, 0.5, 3) is True
    assert kinds.kept(0.0, 0.0, 1) is False
    assert kinds.kept(0.1, 0.0, 1) is False


def test_extra_matches_are_ordinary_weight_and_repeatable():
    matches = kinds.extra_matches({"slop:said voice": 2}, "phrasal")
    assert len(matches) == 2
    assert matches[0].weight == 2
    assert matches[0].category == "phrasal"
    assert matches[0].start < matches[1].start
    assert not matches[0].marker_id.startswith("det-")
    with pytest.raises(ValueError):
        kinds.extra_matches({"det-x": 1}, "structural")


def test_rescore_adds_the_extra_markers():
    row = kinds.Row("llm", "docs", "docs", 500, 500, 0, [], [], {}, {})
    assert kinds.rescore(row, {}, "phrasal") == 0
    assert kinds.rescore(row, {"slop:said voice": 3}, "phrasal") > 0


def test_rescore_scales_extra_markers_with_the_mode():
    hits = {"slop:said voice": 3}
    general = kinds.Row("llm", "general", "general", 500, 500, 0, [], [], {}, {})
    fiction = kinds.Row("llm", "fiction", "fiction", 500, 500, 0, [], [], {}, {})
    docs = kinds.Row("llm", "docs", "docs", 500, 500, 0, [], [], {}, {})
    assert kinds.rescore(fiction, hits, "phrasal") < kinds.rescore(general, hits, "phrasal")
    assert kinds.rescore(docs, hits, "format") < kinds.rescore(general, hits, "format")


def test_overlap_spans_are_counted_without_dropping_either_hit():
    wanted = {("took", "deep"), ("took", "deep", "breath"), ("deep", "breath")}
    words = kinds.tokens("took deep breath")
    hits = kinds.ngram_hits(words, wanted)
    assert set(hits) == {"slop:took deep", "slop:deep breath", "slop:took deep breath"}
    assert kinds.overlap_spans(words, wanted) == 1
    assert kinds.overlap_spans(kinds.tokens("took deep"), wanted) == 0


def test_go_hex_patterns_compile():
    compiled, skipped = kinds.compile_patterns({
        "emoji-decoration": r"(?m)^[ \t]*[-*][ \t]+[\x{2600}-\x{27BF}]",
    })
    assert skipped == 0
    assert kinds.regex_hits("* \u2600 item\n", compiled) == {"chop:emoji-decoration": 1}
    assert kinds.regex_hits("* plain item\n", compiled) == {}


def test_dev_and_holdout_gates():
    base = kinds.Stats(7, 68, 10, 10, 0.80, {"fiction": 0.70, "docs": None})
    auc_up = kinds.Stats(8, 68, 10, 10, 0.81, {"fiction": 0.70, "docs": None})
    ok, branches = kinds.dev_passes(base, auc_up)
    assert ok and branches == frozenset({"auc"})
    model_up = kinds.Stats(7, 73, 10, 10, 0.80, {"fiction": 0.70})
    ok, branches = kinds.dev_passes(base, model_up)
    assert ok and branches == frozenset({"model"})
    short = kinds.Stats(7, 72, 10, 10, 0.809, {"fiction": 0.70})
    assert kinds.dev_passes(base, short)[0] is False
    humans = kinds.Stats(9, 80, 10, 10, 0.90, {"fiction": 0.70})
    assert kinds.dev_passes(base, humans)[0] is False
    dropped = kinds.Stats(7, 80, 10, 10, 0.90, {"fiction": 0.689})
    assert kinds.dev_passes(base, dropped)[0] is False
    edge = kinds.Stats(7, 80, 10, 10, 0.90, {"fiction": 0.69})
    assert kinds.dev_passes(base, edge)[0] is True
    missing = kinds.Stats(7, 80, 10, 10, 0.90, {"fiction": 0.70, "docs": 0.1})
    assert kinds.dev_passes(base, missing)[0] is True

    hold_base = kinds.Stats(2, 23, 10, 10, 0.70, {"fiction": 0.60})
    both = kinds.Stats(3, 24, 10, 10, 0.71, {"fiction": 0.60})
    assert kinds.holdout_ok(hold_base, both, frozenset({"auc", "model"}))
    flat_model = kinds.Stats(3, 23, 10, 10, 0.71, {"fiction": 0.60})
    assert kinds.holdout_ok(hold_base, flat_model, frozenset({"auc", "model"})) is False
    assert kinds.holdout_ok(hold_base, flat_model, frozenset({"auc"})) is True
    flat_auc = kinds.Stats(3, 30, 10, 10, 0.70, {"fiction": 0.60})
    assert kinds.holdout_ok(hold_base, flat_auc, frozenset({"auc"})) is False
    too_many = kinds.Stats(4, 30, 10, 10, 0.80, {"fiction": 0.60})
    assert kinds.holdout_ok(hold_base, too_many, frozenset({"model"})) is False


def test_choose_prefers_the_smaller_subset_then_the_lower_floor():
    assert kinds.choose([(1, 10, True), (2, 4, True), (3, 4, False)]) == 2
    assert kinds.choose([(1, 4, True), (2, 4, True), (3, 4, True)]) == 1
    assert kinds.choose([(1, 10, True), (2, 8, True), (3, 3, True)]) == 3
    assert kinds.choose([(1, 5, False), (2, 3, False), (3, 1, False)]) is None


def test_frozen_subset_is_required_before_a_holdout_rerun():
    assert kinds.FROZEN == {"slop-score": None, "slop-chop": None}
    with pytest.raises(SystemExit):
        kinds.require_frozen()
    assert kinds.require_frozen({"slop-score": 2, "slop-chop": 1}) == {
        "slop-score": 2, "slop-chop": 1,
    }
    with pytest.raises(SystemExit):
        kinds.require_frozen({"slop-score": True, "slop-chop": 1})
    with pytest.raises(SystemExit):
        kinds.require_frozen({"slop-score": None, "slop-chop": 1})


def test_forbidden_corpora_are_refused():
    assert kinds.allowed(Path("corpus")).name == "corpus"
    assert kinds.allowed(Path("corpus_targeted_dev")).name == "corpus_targeted_dev"
    for name in (
        "corpus_fresh", "corpus_fresh_x", "corpus_wp", "corpus_wp_set",
        "corpus_targeted_holdout", "corpus_targeted_holdout2",
    ):
        with pytest.raises(SystemExit):
            kinds.allowed(Path(name))


def test_phrase_loader_reads_only_the_mit_lists(tmp_path: Path):
    path = tmp_path / "slop_list_bigrams.json"
    path.write_text('[["Said Voice"], ["took deep"], ["no"], ["a-b c"]]', encoding="utf-8")
    phrases, skipped = kinds.load_phrases(path)
    assert phrases == {("said", "voice"), ("took", "deep")}
    assert skipped == 2
    with pytest.raises(SystemExit):
        kinds.load_phrases(tmp_path / "slop_list.json")
    with pytest.raises(SystemExit):
        kinds.load_phrases(tmp_path / "large_en.msgpack.gz")
    with pytest.raises(SystemExit):
        kinds.load_pattern_file(tmp_path / "profile.go")


def test_cached_lists_match_the_downloaded_files():
    missing = [p for p in (kinds.BIGRAMS, kinds.TRIGRAMS, kinds.PATTERNS) if not p.exists()]
    if missing:
        pytest.skip(f"slop-score cache not downloaded (git-ignored): {missing[0].name}")
    bigrams, bigram_skips = kinds.load_phrases(kinds.BIGRAMS)
    trigrams, trigram_skips = kinds.load_phrases(kinds.TRIGRAMS)
    assert bigram_skips == 0 and trigram_skips == 0
    assert len(bigrams) == 200
    assert len(trigrams) == 430
    assert len(bigrams | trigrams) == 630
    compiled, skipped = kinds.load_pattern_file(kinds.PATTERNS)
    assert skipped == 0
    assert len(compiled) == 62


def test_pattern_loader_compiles_inline_fixture(tmp_path):
    path = tmp_path / "flag_patterns.json"
    path.write_text(json.dumps({"ok": "foo bar", "bad": "(unclosed"}), encoding="utf-8")
    compiled, skipped = kinds.load_pattern_file(path)
    assert [name for name, _ in compiled] == ["chop:ok"]
    assert skipped == 1
    assert kinds.regex_hits("foo bar here", compiled) == {"chop:ok": 1}


def _passing_dev_rows():
    humans = [kinds.Row("human", "docs", "docs", 500, 1000, 0, [], [], {}, {}) for _ in range(2)]
    models = [
        kinds.Row("llm", "docs", "docs", 500, 1000, 0, [], [], {"slop:said voice": 5}, {})
        for _ in range(5)
    ]
    return humans + models


def test_dev_measure_does_not_read_holdout(monkeypatch):
    seen = []

    def fake_load(path, split):
        seen.append(split)
        if split == "holdout":
            raise AssertionError("holdout read")
        return []

    monkeypatch.setattr(kinds, "_load", fake_load)
    payload = kinds._measure(_passing_dev_rows(), {("said", "voice")}, [])
    assert "holdout" not in seen
    assert payload["holdout_read"] is False
    assert "baseline_holdout" not in payload


def test_holdout_command_refuses_before_any_corpus_read(monkeypatch):
    def boom(path, split):
        raise AssertionError(split)

    monkeypatch.setattr(kinds, "_load", boom)
    with pytest.raises(SystemExit, match="refusing"):
        kinds.main(["--holdout"])


def test_holdout_command_scores_and_prints_the_frozen_floors(capsys, monkeypatch):
    monkeypatch.setattr(kinds, "load_phrases", lambda path: ({("said", "voice")}, 0))
    monkeypatch.setattr(kinds, "load_pattern_file", lambda path: ([], 0))
    monkeypatch.setattr(kinds, "FROZEN", {"slop-score": 1, "slop-chop": 1})
    splits = []

    def fake_load(path, split):
        splits.append(split)
        return []

    def fake_prepare(docs, phrases, patterns):
        return [
            kinds.Row("human", "docs", "docs", 500, 1000, 10, [], [], {}, {}),
            kinds.Row("llm", "docs", "docs", 500, 1000, 10, [], [], {"slop:said voice": 2}, {}),
        ]

    monkeypatch.setattr(kinds, "_load", fake_load)
    monkeypatch.setattr(kinds, "prepare", fake_prepare)
    kinds.main(["--holdout"])
    assert splits == ["dev", "holdout"]
    assert "human_flags" in capsys.readouterr().out


def test_summarize_flags_fiction_at_29_and_other_modes_at_40():
    rows = [
        kinds.Row("human", "fiction", "fiction", 500, 500, 29, [], [], {}, {}),
        kinds.Row("human", "docs", "docs", 500, 500, 39, [], [], {}, {}),
        kinds.Row("llm", "fiction", "fiction", 500, 500, 28, [], [], {}, {}),
        kinds.Row("llm", "docs", "docs", 500, 500, 40, [], [], {}, {}),
    ]
    stats = kinds.summarize(rows, [row.base for row in rows])
    assert (stats.human_flags, stats.model_flags) == (1, 1)
    assert (stats.human_n, stats.model_n) == (2, 2)
    assert stats.genre_auc["fiction"] == 0
    assert stats.genre_auc["docs"] == 1
