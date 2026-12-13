import sys
from pathlib import Path

from clichefix import analyze

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import targeted_check as check
from evallib import Doc


def test_citation_ranges_and_lists_preserve_other_brackets():
    assert check.strip_citations("See [1], [2]–[4] and [5, 6-9]. Keep [ref].") == "See and. Keep [ref]."


def test_offer_removes_only_editorial_tail():
    scene = 'She said, “Where would you like to go?”'
    assert check.strip_offer(scene + "\n\n Options to continue this scene:\n Rewrite it") == scene
    assert check.strip_offer(scene + "\n") == scene + "\n"


def test_integer_cutoff_handles_ties_and_main_guard():
    assert check.fiction_cut([5] * 48 + [15, 15], [12, 12]) == 13
    assert check.fiction_cut([5] * 47 + [15] * 3, [0]) == 16


def test_academic_rescore_keeps_original_report():
    report = analyze("Furthermore, this is valuable.")
    assert check.academic_score(report, 1) == report.score
    assert check.academic_score(report, 0) < report.score
    assert all(m.weight > 0 for m in report.matches)


def test_frozen_run_uses_only_supplied_parameters(monkeypatch, tmp_path, capsys):
    rows = []
    for genre in ("academic", "fiction"):
        for label in ("human", "llm"):
            doc = Doc(file="example", label=label, genre=genre)
            rows.append((doc, analyze("Furthermore, this is valuable.", mode=doc.mode)))

    def fake_load(path, split):
        assert path == tmp_path / "corpus_targeted_holdout" and split == "holdout"
        return rows

    monkeypatch.setattr(check, "ROOT", tmp_path)
    monkeypatch.setattr(check, "load", fake_load)
    monkeypatch.setattr(sys, "argv", ["check", "--holdout", "--academic-factor", "1",
                                      "--fiction-cut", "0"])
    check.main()
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 4
    assert lines[-1].split()[:4] == ["fiction", "frozen", "1/1", "1/1"]
