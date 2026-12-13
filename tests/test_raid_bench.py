"""Unit tests for eval/raid_bench.py helpers (no network, no corpus, no models)."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import new_marker_kinds as kinds
import raid_bench as rb


def _row(i, domain="news", model="human", words=120, attack="none"):
    return {"id": f"id-{i:04d}-{domain}-{model}", "domain": domain, "model": model,
            "decoding": "greedy" if model != "human" else "None", "attack": attack,
            "generation": "word " * words}


def _stream(n_per_cell=200):
    rows = []
    for d in rb.DOMAINS:
        rows += [_row(len(rows) + i, domain=d, model="human") for i in range(n_per_cell)]
        for m in rb.CHAT_MODELS:
            rows += [_row(len(rows) + i, domain=d, model=m) for i in range(n_per_cell)]
    return rows


def test_allocation_is_exactly_1000_plus_1000():
    alloc = rb.allocation()
    assert sum(alloc["human"].values()) == 1000
    assert all(v == 125 for v in alloc["human"].values())
    machine_total = sum(sum(v.values()) for v in alloc["machine"].values())
    assert machine_total == 1000
    for per_model in alloc["machine"].values():
        assert sum(per_model.values()) == 125
        assert set(per_model) == set(rb.CHAT_MODELS)


def test_sampler_is_deterministic_and_balanced():
    first, _ = rb.sample_stream(_stream(), seed=7)
    second, _ = rb.sample_stream(_stream(), seed=7)
    assert [r["id"] for r in first] == [r["id"] for r in second]
    third, _ = rb.sample_stream(_stream(), seed=8)
    assert [r["id"] for r in first] != [r["id"] for r in third]
    by_label = {}
    for r in first:
        by_label.setdefault(r["label"], []).append(r)
    assert len(by_label["human"]) == 1000 and len(by_label["machine"]) == 1000
    per_domain = {}
    for r in by_label["human"]:
        per_domain[r["domain"]] = per_domain.get(r["domain"], 0) + 1
    assert sorted(per_domain.values()) == [125] * 8


def test_short_texts_are_dropped_before_sampling():
    rows = [_row(0, words=30), _row(1, words=120)]
    got, _ = rb.sample_stream(rows, seed=7)
    assert {r["id"] for r in got} == {"id-0001-news-human"}


def test_manifest_roundtrip(tmp_path):
    rows = [{"id": "a", "domain": "news", "model": "human", "decoding": "None", "label": "human"},
            {"id": "b", "domain": "news", "model": "chatgpt", "decoding": "greedy",
             "label": "machine"}]
    path = tmp_path / "manifest.csv"
    rb.write_manifest(path, rows)
    back = rb.read_manifest(path)
    assert back == rows
    with path.open(encoding="utf-8") as fh:
        assert fh.readline().strip() == "id,domain,model,decoding,label"


def test_unknown_model_and_domain_are_skipped_and_logged():
    rows = [_row(0, domain="recipes", model="human"),
            _row(1, domain="recipes", model="gpt2"),
            _row(2, domain="czech-news", model="human"),
            _row(3, domain="recipes", model="chatgpt")]
    got, stats = rb.sample_stream(rows, seed=7)
    assert {r["id"] for r in got} == {"id-0000-recipes-human", "id-0003-recipes-chatgpt"}
    assert stats["skipped_model"] == 1 and stats["skipped_domain"] == 1


def _inline_fixture_files(tmp_path):
    phrases = tmp_path / "slop_list_bigrams.json"
    phrases.write_text(json.dumps([["Said Voice", "x"], ["took deep", "y"],
                                   ["no", "z"], ["a-b c", "w"]]), encoding="utf-8")
    patterns = tmp_path / "flag_patterns.json"
    patterns.write_text(json.dumps({"ok": "foo bar", "bad": "(unclosed"}), encoding="utf-8")
    return phrases, patterns


def test_inline_fixture_covers_loader_paths(tmp_path):
    phrases_path, patterns_path = _inline_fixture_files(tmp_path)
    phrases, skipped = kinds.load_phrases(phrases_path)
    assert phrases == {("said", "voice"), ("took", "deep")}
    assert skipped == 2
    compiled, skipped = kinds.load_pattern_file(patterns_path)
    assert [name for name, _ in compiled] == ["chop:ok"]
    assert skipped == 1
    assert kinds.regex_hits("foo bar here", compiled) == {"chop:ok": 1}


def test_checkpoint_roundtrip_and_resume(tmp_path, monkeypatch):
    monkeypatch.setattr(rb, "OUT", tmp_path)
    assert rb.load_checkpoint() == {}
    with open(tmp_path / "ckpt.json", "a", encoding="utf-8") as fh:
        rb.save_checkpoint(fh, "a", "t1", 12.5, True)
        rb.save_checkpoint(fh, "a", "t2", 0.5, False)
    monkeypatch.setattr(rb, "checkpoint_path", lambda: tmp_path / "ckpt.json")
    done = rb.load_checkpoint()
    assert done == {("a", "t1"): (12.5, True), ("a", "t2"): (0.5, False)}


def test_attacked_rows_are_dropped_before_anything_else():
    rows = [_row(0, model="chatgpt", attack="whitespace"),
            _row(1, model="chatgpt", attack="none"),
            _row(2, model="gpt3", attack="none")]
    got, stats = rb.sample_stream(rows, seed=7)
    assert [r["id"] for r in got] == ["id-0001-news-chatgpt"]
    assert stats["skipped_attack"] == 1
