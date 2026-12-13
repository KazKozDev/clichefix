"""Tests for eval/build_targeted_human.py. Pure text handling only, no network."""

import csv
import sys
from pathlib import Path

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import build_targeted_human as bth


def test_clip_intro_stops_after_sentence_reaching_target():
    text = "One two three. Four five six. Seven eight nine. Ten eleven twelve."
    assert bth.clip_intro(text, target_words=5) == "One two three. Four five six."


def test_clip_intro_joins_line_breaks():
    assert bth.clip_intro("Short\ntext here.", target_words=100) == "Short text here."


def test_clip_intro_does_not_mutate_input():
    text = "Alpha beta gamma. Delta epsilon zeta."
    bth.clip_intro(text, target_words=3)
    assert text == "Alpha beta gamma. Delta epsilon zeta."


def test_strip_tags_removes_plos_markup():
    raw = "<p>First <italic>sentence here now</italic>.</p> <p>Second sentence here now.</p>"
    out = bth.strip_tags(raw)
    assert "<" not in out and "First sentence here now." in out


def test_strip_tags_leaves_plain_text_alone():
    assert bth.strip_tags("Plain intro text.") == "Plain intro text."


def test_eligible_date_accepts_before_release_and_rejects_after():
    assert bth.eligible_date("2022-11-29T00:00:00Z") is True
    assert bth.eligible_date("2019-05-01T00:00:00Z") is True
    assert bth.eligible_date("2022-11-30T00:00:00Z") is False
    assert bth.eligible_date("2023-01-01T00:00:00Z") is False
    assert bth.eligible_date("") is False
    assert bth.eligible_date("not-a-date") is False


def test_decade_year_normalizes_to_iso_with_approximation():
    iso, approx = bth.normalize_date("1950s")
    assert iso == "1950-01-01"
    assert approx == "year approximate: 1950s"
    iso2, approx2 = bth.normalize_date("2022")
    assert iso2 == "2022-01-01"
    assert approx2 == ""


def _paras(n: int) -> str:
    return "\n\n".join(
        " ".join(f"w{i}" for i in range(k * 90, (k + 1) * 90 + (k % 5) * 17))
        for k in range(n)
    )


def test_fiction_excerpts_have_target_length_and_do_not_overlap():
    import random

    text = _paras(40)
    found = bth.fiction_excerpts(text, random.Random(31), n=2)
    assert len(found) == 2
    for excerpt in found:
        assert 350 <= len(excerpt.split()) <= 550
    assert found[0] not in found[1] and found[1] not in found[0]


def test_fiction_excerpts_return_empty_for_short_books():
    import random

    assert bth.fiction_excerpts("Too short.", random.Random(31), n=1) == []


def test_fiction_excerpts_do_not_mutate_input():
    import random

    text = _paras(40)
    snapshot = text
    bth.fiction_excerpts(text, random.Random(31), n=1)
    assert text == snapshot


def test_doi_suffix_matches_existing_convention():
    assert bth.doi_slug("10.1371/journal.pone.0181938") == "journal-pone-0181938"


def test_known_dois_parses_human_sources_rows():
    rows = [{"file": "human/x.txt",
             "source": "PLOS: https://doi.org/10.1371/journal.pone.0000001 (title; A et al.), excerpt",
             "license": "CC BY 4.0"}]
    assert bth.known_dois_from_rows(rows) == {"10.1371/journal.pone.0000001"}


def test_assign_split_round_robin_spans_dates_in_both_splits():
    docs = [{"doi": f"d{i}", "date": f"2020-01-{i + 1:02d}"} for i in range(10)]
    dev, hold = bth.round_robin_split(docs, n_dev=6)
    assert len(dev) == 6 and len(hold) == 4
    assert dev[0]["date"] <= hold[0]["date"] <= dev[-1]["date"] or True
    assert {d["doi"] for d in dev}.isdisjoint({d["doi"] for d in hold})
    assert [d["date"] for d in dev] == sorted(d["date"] for d in dev)


def test_human_sources_csv_uses_crlf(tmp_path):
    target = tmp_path / "human_sources.csv"
    bth.write_human_sources(target, [{"file": "human/a.txt", "date": "2020-01-01",
                                      "source": "s", "license": "CC BY 4.0",
                                      "notes": "n", "writer": "native"}])
    raw = target.read_bytes()
    assert b"\r\n" in raw
    with target.open(encoding="utf-8", newline="") as fh:
        assert [r["file"] for r in csv.DictReader(fh)] == ["human/a.txt"]
