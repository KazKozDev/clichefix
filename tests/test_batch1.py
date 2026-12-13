"""Pure helpers for eval/batch1.py. No corpus reads."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import batch1


def test_keep_one_prefers_the_longer_span_then_the_heavier_weight():
    short = batch1.Hit("short", "fiction", 3, 6, 10, "fiction")
    long = batch1.Hit("long", "phrasal", 2, 0, 10, "slop")
    kept, dropped = batch1.keep_one([short, long])
    assert [hit.id for hit in kept] == ["long"]
    assert [(hit.id, keeper) for hit, keeper in dropped] == [("short", "long")]
    light = batch1.Hit("light", "phrasal", 1, 0, 5, "slop")
    heavy = batch1.Hit("heavy", "fiction", 3, 0, 5, "fiction")
    kept, dropped = batch1.keep_one([light, heavy])
    assert [hit.id for hit in kept] == ["heavy"]
    assert dropped[0][0].id == "light"


def test_keep_one_leaves_disjoint_spans_and_whole_text_rules():
    left = batch1.Hit("left", "phrasal", 2, 0, 4, "slop")
    right = batch1.Hit("right", "fiction", 2, 5, 9, "fiction")
    whole = batch1.Hit("rule-staccato", "structural", 1, -1, -1, "rule")
    kept, dropped = batch1.keep_one([left, right, whole])
    assert dropped == []
    assert {hit.id for hit in kept} == {"left", "right", "rule-staccato"}


def test_choose_drop_stops_inside_the_caps_and_clears_excess_first():
    assert batch1.choose_drop((7, 2), {"a": (6, 2, 10, 0.5)}) is None
    without = {
        "noisy": (8, 2, 90, 0.9),
        "quiet": (7, 2, 70, 0.8),
        "wp": (7, 4, 95, 0.99),
    }
    assert batch1.choose_drop((9, 3), without) == "quiet"
    tied = {
        "b": (7, 2, 40, 0.5),
        "a": (7, 2, 40, 0.5),
    }
    assert batch1.choose_drop((8, 2), tied) == "a"


def test_pick_scoring_requires_the_auc_margin_and_both_human_caps():
    assert batch1.pick_scoring(0.80, 0.83, 4, 2) == "logistic"
    assert batch1.pick_scoring(0.80, 0.81, 4, 2) == "hand"
    assert batch1.pick_scoring(0.80, 0.90, 8, 1) == "hand"
    assert batch1.pick_scoring(0.80, 0.90, 4, 3) == "hand"


def test_phrase_counts_match_the_slop_counter_and_fiction_counts_match_features():
    import new_marker_kinds as kinds
    import wp_fiction_markers as wfm

    text = "She could hear the rain. A young woman leaned forward in the bakery."
    expect = kinds.ngram_hits(kinds.tokens(text), set(wfm.SLOP11))
    got = batch1.phrase_hits(text, set(wfm.SLOP11), "slop:", "phrasal", 2, "slop")
    assert sorted(hit.id for hit in got) == sorted(
        marker for marker, count in expect.items() for _ in range(count))
    story = "I\u2019d buy bread in the rain. The hollow night."
    feats = wfm.features(story)
    counts = {}
    for hit in batch1.fiction_hits(story, batch1.FICTION_KEYS, 2):
        counts[hit.id] = counts.get(hit.id, 0) + 1
    for key in batch1.FICTION_KEYS:
        assert counts.get(key, 0) == feats.get(key, 0)


def test_rule_spans_follow_the_library_booleans():
    import error_analysis as ea

    frame = "This study examined the gap."
    hit = batch1.rule_hit("stock_frame", frame, 3)
    assert hit is not None and hit.start >= 0
    assert ea.has_stock_frame(frame[hit.start:hit.end]) or "examined" in frame[hit.start:hit.end]
    staccato = " ".join(["Go now."] * 8)
    assert ea.has_staccato(staccato)
    whole = batch1.rule_hit("staccato", staccato, 1)
    assert whole is not None and whole.start < 0
    assert batch1.rule_hit("scene_opener", "Nothing scenic here.", 3) is None


def test_wiki_block_is_optional_and_checked():
    assert batch1.wiki_proposal(None) == []
    assert batch1.wiki_proposal("prose only") == []
    text = """```batch1-wiki
{"markers": [{"id": "wiki:foo bar", "kind": "phrase", "pattern": "foo bar", "category": "phrasal", "weight": 2}]}
```"""
    assert batch1.wiki_proposal(text)[0]["id"] == "wiki:foo bar"
    with pytest.raises(ValueError):
        batch1.wiki_proposal('```batch1-wiki\n{"markers": [{"id": "x"}]}\n```')


def test_pool_refuses_an_open_freeze_before_reading_a_slice(tmp_path):
    with pytest.raises(SystemExit):
        batch1.run_pool(1, {"complete": False}, root=tmp_path, wiki_path=tmp_path / "missing.md")
    assert not (tmp_path / "pool").exists()


def test_slice_meta_needs_both_labels_and_holdout_paths_are_refused(tmp_path):
    folder = tmp_path / "pool" / "slice_1"
    folder.mkdir(parents=True)
    meta = folder / "meta.csv"
    meta.write_text("file,label\na.txt,human\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        batch1.slice_corpus(tmp_path, 1)
    meta.write_text("file,label\na.txt,human\nb.txt,llm\n", encoding="utf-8")
    assert batch1.slice_corpus(tmp_path, 1) == folder.resolve()
    with pytest.raises(SystemExit):
        batch1.refuse_unsealed(tmp_path / "corpus_fresh" / "meta.csv")
    with pytest.raises(SystemExit):
        batch1.slice_corpus(tmp_path, 0)


def test_frozen_hand_record_is_complete_only_with_patterns():
    good = {
        "complete": True,
        "markers": [{"id": "slop:could hear", "pattern": "could hear", "category": "phrasal",
                     "weight": 2, "kind": "phrase"}],
        "scoring": "hand",
        "cuts": {"fiction": 29, "other": 40},
        "binoculars": {"changes_score": False},
        "wiki": [],
    }
    assert batch1.frozen_complete(good)
    bad = dict(good)
    bad["markers"] = [{"id": "x", "category": "phrasal", "weight": 2, "kind": "phrase"}]
    assert batch1.frozen_complete(bad) is False
    assert batch1.frozen_complete({"complete": False}) is False


def test_rule3_uses_the_wiki_finder_and_skips_an_embedded_list():
    import wiki_signs

    text = "Speed, safety, and clarity. We value speed, safety, and clarity, plus care."
    marker = {"id": "rule3", "pattern": wiki_signs.RE_RULE3.pattern,
              "category": "structural", "weight": 3, "group": "wiki"}
    hits = batch1.span_hits(text, marker)
    assert [(hit.start, hit.end) for hit in hits] == wiki_signs.find_rule3(text)
    assert len(hits) == 1
    bad = dict(marker)
    bad["pattern"] = "other"
    with pytest.raises(SystemExit):
        batch1.span_hits(text, bad)


def test_rule3_is_in_the_joint_set_and_is_not_a_triad_duplicate_on_disagreement():
    import wiki_signs

    markers = {item["id"]: item for item in batch1.proposed_markers()}
    assert markers["rule3"]["weight"] == 3
    assert markers["rule3"]["pattern"] == wiki_signs.RE_RULE3.pattern
    assert batch1.triad_duplicate(0.95, 0.9, 0.9, 0.9)
    assert batch1.triad_duplicate(0.03, 0.08, 0.3, 0.02) is False


def _write_slice(tmp_path, genre="fiction", skip_files=(), mode=""):
    folder = tmp_path / "pool" / "slice_1"
    folder.mkdir(parents=True, exist_ok=True)
    rows = [("a.txt", "human"), ("b.txt", "llm")]
    for name, _label in rows:
        if name not in skip_files:
            (folder / name).write_text("A short note about the rain.", encoding="utf-8")
    mode_col = ",mode" if mode else ""
    mode_val = f",{mode}" if mode else ""
    lines = [f"file,label,genre{mode_col}"]
    for name, label in rows:
        lines.append(f"{name},{label},{genre}{mode_val}")
    (folder / "meta.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return folder


def test_slice_verdict_keeps_humans_at_or_under_shipped_and_asks_for_the_auc_margin():
    base = {"human_flags": 2, "auc": 0.70}
    hand = {"human_flags": 2, "auc": 0.75}
    logistic = {"human_flags": 2, "auc": 0.78}
    verdict = batch1.slice_verdict(base, hand, logistic)
    assert verdict == {"shipped": "BASE", "hand": "PASS", "logistic": "PASS"}
    logistic["auc"] = 0.76
    assert batch1.slice_verdict(base, hand, logistic)["logistic"] == "FAIL"
    hand["human_flags"] = 3
    assert batch1.slice_verdict(base, hand, logistic)["hand"] == "FAIL"


def test_logistic_names_follow_sorted_keys():
    frozen = {"coefficients": {"weights": {"b": 1.0, "a": 2.0}}}
    assert batch1.logistic_names(frozen) == ["a", "b"]


def test_slice_prints_shipped_hand_and_logistic_with_a_verdict(tmp_path, capsys):
    _write_slice(tmp_path)
    batch1.run_pool(1, root=tmp_path, wiki_path=tmp_path / "no-report.md")
    out = capsys.readouterr().out
    assert "shipped" in out and "hand" in out and "logistic" in out
    assert "PASS" in out or "FAIL" in out
    assert "missing: 0" in out
    assert "fiction:" in out
    saved = tmp_path / "results" / "batch1_slice1.json"
    payload = json.loads(saved.read_text(encoding="utf-8"))
    assert len(payload["files_sha256"]) == 64
    with pytest.raises(SystemExit, match="already"):
        batch1.run_pool(1, root=tmp_path, wiki_path=tmp_path / "no-report.md")


def test_missing_file_is_counted_and_does_not_seal_the_slice(tmp_path, capsys):
    _write_slice(tmp_path, skip_files={"b.txt"})
    with pytest.raises(SystemExit, match="missing: 1"):
        batch1.run_pool(1, root=tmp_path, wiki_path=tmp_path / "no-report.md")
    err = capsys.readouterr().out
    assert "missing: 1" in err
    assert not (tmp_path / "results" / "batch1_slice1.json").exists()


def test_unknown_genre_and_a_disagreeing_mode_fail_before_a_result(tmp_path):
    _write_slice(tmp_path, genre="news")
    with pytest.raises(SystemExit, match="unknown genre"):
        batch1.run_pool(1, root=tmp_path, wiki_path=tmp_path / "no-report.md")
    assert not (tmp_path / "results").exists()
    _write_slice(tmp_path, mode="general")
    with pytest.raises(SystemExit, match="mode"):
        batch1.run_pool(1, root=tmp_path, wiki_path=tmp_path / "no-report.md")


def test_a_file_symlink_into_a_sealed_folder_is_refused(tmp_path):
    sealed = tmp_path / "corpus_wp_holdout"
    sealed.mkdir()
    (sealed / "secret.txt").write_text("sealed text", encoding="utf-8")
    folder = _write_slice(tmp_path)
    (folder / "a.txt").unlink()
    (folder / "a.txt").symlink_to(sealed / "secret.txt")
    with pytest.raises(SystemExit):
        batch1.run_pool(1, root=tmp_path, wiki_path=tmp_path / "no-report.md")
    assert not (tmp_path / "results" / "batch1_slice1.json").exists()
    sealed_slice = tmp_path / "corpus_wp_holdout" / "slice_9"
    sealed_slice.mkdir()
    (sealed_slice / "meta.csv").write_text(
        "file,label\na.txt,human\nb.txt,llm\n", encoding="utf-8")
    pool = tmp_path / "pool"
    link = pool / "slice_9"
    link.symlink_to(sealed_slice, target_is_directory=True)
    with pytest.raises(SystemExit):
        batch1.slice_corpus(tmp_path, 9)


def test_batch_sources_have_no_absolute_home_path():
    root = Path(__file__).resolve().parents[1] / "eval"
    for path in root.glob("batch1*.py"):
        assert "/Users/" not in path.read_text(encoding="utf-8")


def _write_set(tmp_path, name="tiny_set", genre="academic", skip_files=()):
    folder = tmp_path / name
    folder.mkdir()
    rows = [("a.txt", "human"), ("b.txt", "llm")]
    for file_name, _label in rows:
        if file_name not in skip_files:
            (folder / file_name).write_text("A short note about the method.", encoding="utf-8")
    lines = ["file,label,genre"]
    for file_name, label in rows:
        lines.append(f"{file_name},{label},{genre}")
    (folder / "meta.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return folder


def test_sealed_cap_is_stated_before_a_set_is_opened():
    source = (Path(__file__).resolve().parents[1] / "eval" / "batch1_slice.py").read_text()
    assert "shipped human flags on that same set" in source
    assert "7 and 2 are not scaled" in source


def test_sealed_set_prints_the_genre_table_once(tmp_path, capsys):
    _write_set(tmp_path)
    batch1.run_sealed(tmp_path / "tiny_set", root=tmp_path, wiki_path=tmp_path / "no.md")
    out = capsys.readouterr().out
    assert "missing: 0" in out
    assert "shipped" in out and "hand" in out and "logistic" in out
    assert "PASS" in out or "FAIL" in out
    assert "academic:" in out
    assert "same set" in out
    saved = tmp_path / "results" / "batch1_tiny_set.json"
    payload = json.loads(saved.read_text(encoding="utf-8"))
    assert payload["set"] == "tiny_set"
    assert payload["shipped"]["human_n"] == 1 and payload["shipped"]["model_n"] == 1
    assert len(payload["files_sha256"]) == 64
    with pytest.raises(SystemExit, match="already"):
        batch1.run_sealed(tmp_path / "tiny_set", root=tmp_path, wiki_path=tmp_path / "no.md")


def test_sealed_set_missing_file_does_not_write(tmp_path, capsys):
    _write_set(tmp_path, skip_files={"b.txt"})
    with pytest.raises(SystemExit, match="missing: 1"):
        batch1.run_sealed(tmp_path / "tiny_set", root=tmp_path, wiki_path=tmp_path / "no.md")
    assert "missing: 1" in capsys.readouterr().out
    assert not (tmp_path / "results" / "batch1_tiny_set.json").exists()


def test_sealed_set_refuses_any_other_folder_name_before_reading():
    with pytest.raises(SystemExit, match="not a stage-1"):
        batch1.run_sealed("corpus_fresh")
    with pytest.raises(SystemExit, match="not a stage-1"):
        batch1.run_sealed("corpus_targeted_holdout")


def test_files_inside_a_holdout_named_folder_are_scored(tmp_path, capsys):
    _write_set(tmp_path, name="play_holdout", genre="fiction")
    batch1.run_sealed(tmp_path / "play_holdout", root=tmp_path, wiki_path=tmp_path / "no.md")
    assert "fiction:" in capsys.readouterr().out
    assert (tmp_path / "results" / "batch1_play_holdout.json").is_file()


def test_sealed_file_that_leaves_the_set_is_refused(tmp_path):
    outside = tmp_path / "corpus_fresh"
    outside.mkdir()
    (outside / "secret.txt").write_text("sealed text", encoding="utf-8")
    folder = _write_set(tmp_path)
    (folder / "a.txt").unlink()
    (folder / "a.txt").symlink_to(outside / "secret.txt")
    with pytest.raises(SystemExit):
        batch1.run_sealed(folder, root=tmp_path, wiki_path=tmp_path / "no.md")
    assert not (tmp_path / "results" / "batch1_tiny_set.json").exists()


def test_shipped_freeze_is_complete_and_binoculars_does_not_change_the_score():
    frozen = batch1.FROZEN
    assert batch1.frozen_complete(frozen)
    assert frozen["scoring"] == "logistic"
    assert frozen["binoculars"]["changes_score"] is False
    assert frozen["wiki"] == []
    assert frozen["dropped"] == [
        "rule3", "slop:first time", "rule-scene_opener", "rule-stock_frame"]
    assert all(item["id"] != "rule3" for item in frozen["markers"])
