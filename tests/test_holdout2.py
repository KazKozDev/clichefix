"""New holdout2 helpers in eval/build_targeted_human.py. No network, no corpus reads
except the repo's own provenance CSVs (meta, never texts)."""

import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import build_targeted_human as bth


def _pool(n):
    return [{"doi": f"10.1371/journal.pone.{i:07d}", "date": f"20{10 + (i % 12)}-05-01",
             "text": "word " * 450, "source": {}} for i in range(n)]


def test_select_takes_n_without_mutating_input():
    pool = _pool(60)
    snapshot = [d["doi"] for d in pool]
    picked = bth.select_holdout2(pool, 40, seed=7)
    assert len(picked) == 40
    assert [d["doi"] for d in pool] == snapshot
    assert len({d["doi"] for d in picked}) == 40


def test_select_is_deterministic_for_same_seed():
    pool = _pool(60)
    a = [d["doi"] for d in bth.select_holdout2(pool, 40, seed=7)]
    b = [d["doi"] for d in bth.select_holdout2(pool, 40, seed=7)]
    assert a == b


def test_select_too_few_raises_instead_of_silently_shorting():
    with pytest.raises(SystemExit):
        bth.select_holdout2(_pool(10), 40, seed=7)


def test_known_dois_default_unchanged_without_extra_dirs(tmp_path):
    base = bth.known_dois_from_repo()
    assert base  # the real repo sets already have DOIs
    assert bth.known_dois_from_repo() == base


def test_known_dois_extra_dirs_add_targeted_sets():
    base = bth.known_dois_from_repo()
    wider = bth.known_dois_from_repo("corpus_targeted_dev", "corpus_targeted_holdout")
    assert wider > base  # targeted sets contribute DOIs the main sets lack
