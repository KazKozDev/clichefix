"""The evaluation scripts (eval/): corpus checks, metrics, scoring search. Uses a tiny synthetic corpus."""

import csv
import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import build_meta  # noqa: E402  (needs the sys.path entry above)
import evallib  # noqa: E402
import make_prompt_sheet  # noqa: E402
import run_eval  # noqa: E402
import tune_weights  # noqa: E402

FIX = Path(__file__).parent / "fixtures"
LLM = (FIX / "llm_essay.txt").read_text()
HUMAN = (FIX / "human_essay.txt").read_text()


@pytest.fixture
def corpus(tmp_path):
    (tmp_path / "llm").mkdir()
    (tmp_path / "human").mkdir()
    for model in ("gpt", "claude"):
        for n in range(1, 7):
            (tmp_path / "llm" / f"{model}__biz-0{n}__plain.txt").write_text(f"Note {n}. " + LLM)
    rows = []
    for n in range(1, 13):
        name = f"human/business__h{n:02d}.txt"
        (tmp_path / name).write_text(f"Note {n}. " + HUMAN)
        rows.append({"file": name, "date": "2019-05-01", "source": "test", "license": "CC0", "notes": ""})
    with (tmp_path / "human_sources.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["file", "date", "source", "license", "notes"])
        w.writeheader()
        w.writerows(rows)
    return tmp_path


def write_meta(corpus):
    rows, problems = build_meta.build(corpus)
    assert not [p for p in problems if "warning" not in p], problems
    with (corpus / "meta.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=evallib.META_FIELDS)
        w.writeheader()
        w.writerows(rows)
    return rows


# ---------------------------------------------------------------- metrics
def test_auc_values():
    assert evallib.auc([3, 4], [1, 2]) == 1.0
    assert evallib.auc([1, 2], [3, 4]) == 0.0
    assert evallib.auc([1, 2], [1, 2]) == 0.5
    assert evallib.auc([], [1]) is None


def test_rate_and_bootstrap():
    assert evallib.rate_at([10, 50, 60], 40) == pytest.approx(2 / 3)
    fpr, tpr = evallib.bootstrap_ci([10] * 20, [90] * 20, 40, n=200)
    assert fpr == (0.0, 0.0) and tpr == (1.0, 1.0)


def test_fisher_known_value():
    assert evallib.fisher_one_sided(8, 2, 1, 9) == pytest.approx(0.0029, abs=5e-4)  # strong association
    assert evallib.fisher_one_sided(5, 5, 5, 5) > 0.4  # none


def test_split_is_stable_and_roughly_70_30():
    assert evallib.assign_split("biz-01") == evallib.assign_split("biz-01")
    shares = [evallib.assign_split(f"k{i}") == "dev" for i in range(1000)]
    assert 0.6 < sum(shares) / 1000 < 0.8


# ---------------------------------------------------------------- prompts
def test_prompts_are_consistent():
    prompts = evallib.load_prompts()
    ids = [p["id"] for p in prompts]
    assert len(ids) == len(set(ids))
    assert {p["genre"] for p in prompts} == set(evallib.GENRE_MODE)
    core = [p for p in prompts if p["core"]]
    assert len(core) == 10 and all(sum(p["genre"] == g for p in core) == 2 for g in evallib.GENRE_MODE)
    assert {"plain", "no_cliches", "humanize", "edited"} == {v["id"] for v in evallib.load_variants()}


def test_prompt_sheet_counts():
    counts = {p: len(make_prompt_sheet.build(p)) for p in make_prompt_sheet.PHASES}
    assert counts == {"A": 60, "B": 90, "C": 100}
    stems = [r[0] for p in make_prompt_sheet.PHASES for r in make_prompt_sheet.build(p)]
    assert len(stems) == len(set(stems))
    assert all(build_meta.LLM_NAME.match(s) for s in stems)


# ---------------------------------------------------------------- build_meta
def test_build_meta_ok(corpus):
    rows, problems = build_meta.build(corpus)
    assert len(rows) == 24
    assert {r["label"] for r in rows} == {"human", "llm"}
    llm = [r for r in rows if r["label"] == "llm"]
    assert {r["genre"] for r in llm} == {"business"} and llm[0]["variant"] == "plain"
    # same prompt id -> same split for both models
    by_prompt = {}
    for r in llm:
        by_prompt.setdefault(r["prompt_id"], set()).add(r["split"])
    assert all(len(s) == 1 for s in by_prompt.values())
    assert all("warning" in p for p in problems)  # only the empty-version warnings


def test_build_meta_flags_bad_files(corpus):
    (corpus / "llm" / "badname.txt").write_text(LLM)
    (corpus / "llm" / "gpt__zzz-99__plain.txt").write_text(LLM)
    (corpus / "llm" / "gpt__biz-01__shiny.txt").write_text(LLM)
    (corpus / "human" / "business__nosource.txt").write_text(HUMAN)
    (corpus / "human" / "poetry__x.txt").write_text(HUMAN)
    problems = " | ".join(build_meta.build(corpus)[1])
    for needle in ("badname.txt", "unknown prompt id zzz-99", "unknown variant shiny",
                   "business__nosource.txt: missing in human_sources.csv", "poetry__x.txt"):
        assert needle in problems


def test_human_text_after_chatgpt_release_is_rejected(corpus):
    src = corpus / "human_sources.csv"
    src.write_text(src.read_text().replace("2019-05-01", "2023-01-02", 1))
    problems = " | ".join(build_meta.build(corpus)[1])
    assert "not before 2022-11-30" in problems


def test_writer_column_defaults_to_native_and_rejects_unknown(corpus):
    assert {r["writer"] for r in build_meta.build(corpus)[0] if r["label"] == "human"} == {"native"}
    src = corpus / "human_sources.csv"
    rows = list(csv.DictReader(src.open(newline="")))
    rows[0]["writer"] = "robot"
    with src.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=[*rows[0]])
        w.writeheader()
        w.writerows(rows)
    assert "writer must be one of" in " | ".join(build_meta.build(corpus)[1])


def test_incomplete_source_row_is_rejected(corpus):
    src = corpus / "human_sources.csv"
    src.write_text(src.read_text().replace(",test,CC0,", ",test,,", 1))
    assert "needs date, source and license" in " | ".join(build_meta.build(corpus)[1])


def test_meta_keeps_hand_filled_fields(corpus):
    write_meta(corpus)
    text = (corpus / "meta.csv").read_text().replace("gpt,,", "gpt,gpt-5.2,", 1)
    (corpus / "meta.csv").write_text(text)
    rows, _ = build_meta.build(corpus)
    assert any(r["version"] == "gpt-5.2" for r in rows)


# ---------------------------------------------------------------- run_eval / tune
def test_evaluate_separates_the_two_fixtures(corpus):
    write_meta(corpus)
    docs = evallib.load_docs(corpus)
    assert len(docs) == 24
    res = run_eval.evaluate(docs, boot=50, with_markers=True)
    assert res["overall"]["auc"] > 0.95
    assert res["at_thresholds"][40]["fpr"] == 0.0 and res["at_thresholds"][40]["tpr"] == 1.0
    assert set(res["by_model"]) == {"gpt", "claude"} and res["by_variant"].keys() == {"plain"}
    assert res["markers"] and all(r["human_docs"] == 0 for r in res["markers"]
                                       if r["llm_docs"] == 12 and not r["id"].startswith("div-"))
    assert res["missed_llm"][0]["score"] >= res["worst_false_positives"][0]["score"]


def test_load_docs_filters(corpus):
    write_meta(corpus)
    dev, hold = evallib.load_docs(corpus, split="dev"), evallib.load_docs(corpus, split="holdout")
    assert len(dev) + len(hold) == 24
    assert {d.genre for d in evallib.load_docs(corpus, genre="fiction")} == set()


def test_marker_table_marks_wrong_way_marker():
    class R:
        def __init__(self, ids):
            self.matches = [type("M", (), {"marker_id": i}) for i in ids]
            self.signals = []

    docs = [evallib.Doc(file=f"h{i}", label="human", genre="business") for i in range(10)] + \
           [evallib.Doc(file=f"l{i}", label="llm", genre="business") for i in range(10)]
    reports = [R(["x", "y"]) for _ in range(10)] + [R(["y"] if i < 9 else ["y", "z"]) for i in range(10)]
    rows = {r["id"]: r for r in run_eval.marker_table(docs, reports, 3)}
    assert rows["x"]["verdict"] == "wrong way"
    assert rows["y"]["verdict"] == "unclear"
    assert rows["z"]["verdict"] == "too few"


def test_rescore_restores_constants_and_search_meets_target(corpus):
    from clichefix import scoring

    write_meta(corpus)
    docs = evallib.load_docs(corpus)
    reports = evallib.analyze_docs(docs)
    before = (scoring.SATURATION, scoring.SIGNAL_UNIT)
    low = tune_weights.rescore(reports, {"SATURATION": 5.0})
    high = tune_weights.rescore(reports, {"SATURATION": 500.0})
    assert (scoring.SATURATION, scoring.SIGNAL_UNIT) == before
    assert sum(low) > sum(high)
    params, fpr, tpr = tune_weights.search(docs, reports, 0.05)
    assert set(params) == set(tune_weights.GRID) and fpr <= 0.05 and tpr == 1.0


def test_weight_for_lift():
    assert [tune_weights.weight_for(x) for x in (1, 2, 4, 8, 16, 100)] == [1, 2, 3, 4, 5, 5]


def test_auto_mode_agreement_is_reported(corpus):
    write_meta(corpus)
    res = run_eval.evaluate(evallib.load_docs(corpus), boot=20, mode="auto")
    assert 0.0 <= res["auto_mode"]["agreement"] <= 1.0
    assert sum(res["auto_mode"]["pairs"].values()) == 24


def test_find_markers_ranks_a_planted_phrase(corpus):
    import find_markers
    write_meta(corpus)
    docs = evallib.load_docs(corpus)
    for d in docs:  # plant one phrase in every model text, across all prompts
        if d.label != "human":
            d.text += " It is worth noting the planted phrase."
    rows, nh, nm = find_markers.find(docs, sizes=(3,), min_prompts=2, min_docs=2)
    assert nh > 0 and nm > 0
    assert any(r["phrase"] == "worth noting the" for r in rows)
    assert all(r["human_docs"] < r["model_docs"] for r in rows)


def test_find_markers_style_table_has_all_sources(corpus):
    import find_markers
    write_meta(corpus)
    table = find_markers.style_table(evallib.load_docs(corpus))
    assert "human" in table and len(table) >= 2
