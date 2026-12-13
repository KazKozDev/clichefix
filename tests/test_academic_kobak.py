import sys
from pathlib import Path

from clichefix import analyze

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import academic_kobak as k


def test_prevalence_pools_abstracts_and_normalizes_2024():
    counts = [2, 0, 0, 2]
    totals = [40, 30, 30, 50]
    assert k.prevalence(counts, totals) == (.02, 2)
    assert k.prevalence([0, 0, 0, 4], totals) == (0, None)


def test_weight_uses_exact_surface_and_historical_frequency():
    evidence = {"pivotal": (.002, 2), "furthermore": (.01, 1),
                "rare": (.0001, .9), "rises": (.005, 3)}
    styles = {"pivotal"}
    rule = k.VARIANTS["boost"]
    assert k.word_factor("Pivotal", evidence, styles, rule) == 2
    assert k.word_factor("furthermore", evidence, styles, rule) == 0
    assert k.word_factor("rises", evidence, styles, rule) == 0
    assert k.word_factor("rare", evidence, styles, rule) == 1
    assert k.word_factor("pivotally", evidence, styles, rule) == 1


def test_corroboration_counts_distinct_words():
    assert k.support("Delves, DELVES; interwoven.", {"delves", "interwoven"}) == 2
    assert k.support("redelvest", {"delves"}) == 0


def test_excess_content_keeps_its_weight():
    evidence = {"significant": (.18, 1.3), "furthermore": (.06, 1.3)}
    rule = k.VARIANTS["zero"]
    assert k.word_factor("significant", evidence, set(), rule, {"significant"}) == 1
    assert k.word_factor("furthermore", evidence, set(), rule, {"significant"}) == 0


def test_rate_gate_scales_with_length():
    rule = k.VARIANTS["density-1"]
    assert rule.discount(4, 400) == 1
    assert rule.discount(4, 401) == .5


def test_academic_only_and_baseline():
    text = "Furthermore, this is valuable."
    report = analyze(text)
    args = (report, {"furthermore": (.01, 1)}, set(), {"lex-furthermore"}, 0)
    assert k.adjust("business", *args, k.VARIANTS["boost"]) == report.score
    assert k.adjust("academic", *args, k.VARIANTS["baseline"]) == report.score
    assert k.adjust("academic", *args, k.VARIANTS["boost"]) < report.score


def test_human_only_confirmation_metrics():
    assert k.measure([("human", 39, 40), ("human", 40, 40)]) == (1, 2, 0, 0, None)


def test_gates_use_counts_and_unrounded_auc():
    main = (7, 119, 68, 133, .81958)
    target = (5, 50, 43, 50, .9)
    assert k.passes(target, main, main)
    assert not k.passes((5, 50, 42, 50, .9), main, main)
    assert not k.passes(target, (*main[:4], main[4] - .000001), main)


def test_confirmation_uses_human_manifest_without_metadata(tmp_path):
    (tmp_path / "human").mkdir()
    files = [f"human/academic__example-{i}.txt" for i in range(40)]
    for name in files:
        (tmp_path / name).write_text("Example introduction.")
    (tmp_path / "human_sources.csv").write_text("file\n" + "\n".join(files))

    docs = k.confirmation_docs(tmp_path)
    assert [d.file for d in docs] == files
    assert {d.label for d in docs} == {"human"}
