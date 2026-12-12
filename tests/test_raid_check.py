"""RAID check (TODO 11.3): the threshold at 5% false positives and the per-model, per-attack table. No data download."""

import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import evallib
import raid_check

pd = pytest.importorskip("pandas")


def fake_scores(texts):
    """A stand-in for clichefix: texts that contain 'delve' score 90, the others 10."""
    return [90.0 if "delve" in t else 10.0 for t in texts]


def make_frame():
    rows = []
    for i in range(40):  # human texts, one in forty looks like a model text
        rows.append({"model": "human", "attack": "none", "text": "delve here" if i == 0 else f"plain human text {i}"})
    for model in ("gpt2", "mistral"):
        for i in range(10):
            rows.append({"model": model, "attack": "none", "text": "we delve into it" if i < 8 else "plain model text"})
    for i in range(10):
        rows.append({"model": "gpt2", "attack": "homoglyph", "text": "we dеlve into it"})  # the attack hides 'delve'
        rows.append({"model": "human", "attack": "homoglyph", "text": f"plain human text {i}"})
    return pd.DataFrame(rows)


def test_caught_at_counts_texts_strictly_above_the_human_cut():
    human = [float(s) for s in range(1, 21)]  # 5% of 20 is one text: the cut is the second highest, 19

    assert evallib.caught_at(human, [20.0, 19.0, 5.0], 0.05) == pytest.approx(1 / 3)


def test_caught_at_with_all_human_scores_tied_catches_only_higher_ones():
    assert evallib.caught_at([10.0] * 20, [10.0, 11.0], 0.05) == 0.5


def test_select_rows_is_deterministic_and_bounded():
    df = make_frame()

    first = raid_check.select_rows(df, 5, seed=1, model="gpt2", attack="none")
    again = raid_check.select_rows(df, 5, seed=1, model="gpt2", attack="none")

    assert len(first) == 5
    assert list(first.index) == list(again.index)
    assert set(first["model"]) == {"gpt2"} and set(first["attack"]) == {"none"}


def test_select_rows_returns_all_when_fewer_than_asked():
    assert len(raid_check.select_rows(make_frame(), 99, seed=1, model="mistral", attack="none")) == 10


def test_run_sets_the_cut_on_clean_human_texts_and_reports_each_model():
    result = raid_check.run(make_frame(), fake_scores, fpr=0.05, per_model=10, per_attack=10, seed=1)

    assert result.cut == 10.0  # 1 of 40 human texts scores 90 (2.5%), so the 5% cut sits at the plain level
    assert result.by_model["gpt2"].rate == pytest.approx(0.8)
    assert result.by_model["mistral"].n == 10


def test_run_shows_an_attack_that_hides_the_marker():
    result = raid_check.run(make_frame(), fake_scores, fpr=0.05, per_model=10, per_attack=10, seed=1)

    attack = result.by_attack["homoglyph"]
    assert attack.machine_rate == 0.0 and attack.human_rate == 0.0
    assert attack.machine_n == 10 and attack.human_n == 10


def test_run_needs_clean_human_texts():
    df = make_frame()
    df = df[df["model"] != "human"]

    with pytest.raises(ValueError, match="human"):
        raid_check.run(df, fake_scores, fpr=0.05, per_model=10, per_attack=10, seed=1)


def make_domain_frame():
    """Two domains; in 'news' model texts say 'delve', in 'books' they do not (so nothing is caught there)."""
    rows = []
    for domain in ("news", "books"):
        for i in range(40):
            rows.append({"model": "human", "attack": "none", "domain": domain,
                         "text": "delve here" if (domain == "news" and i == 0) else f"plain {domain} text {i}"})
        for model in ("gpt2", "gpt4"):
            for i in range(10):
                said = "we delve into it" if domain == "news" else "a calm sentence"
                rows.append({"model": model, "attack": "none", "domain": domain, "text": said})
    return pd.DataFrame(rows)


def test_thin_keeps_at_most_the_cap_per_domain_model_and_attack():
    df = make_domain_frame()

    thin = raid_check.thin(df, per_cell=4, seed=1, human_cap=30)

    assert (thin[thin["model"] == "gpt2"].groupby("domain").size() == 4).all()
    assert (thin[thin["model"] == "human"].groupby("domain").size() == 30).all()


def test_thin_is_deterministic():
    df = make_domain_frame()

    assert list(raid_check.thin(df, 4, 1, 30).index) == list(raid_check.thin(df, 4, 1, 30).index)


def test_load_reads_every_file_of_a_folder_and_drops_other_languages(tmp_path):
    for n, domain in enumerate(("news", "german", "books")):
        frame = pd.DataFrame({"model": ["human"] * 3, "attack": ["none"] * 3, "domain": [domain] * 3,
                              "generation": [f"{domain} {i}" for i in range(3)]})
        frame.to_parquet(tmp_path / f"000{n}.parquet")

    df = raid_check.load(tmp_path, per_cell=10, seed=1)

    assert sorted(set(df["domain"])) == ["books", "news"] and len(df) == 6 and "text" in df


def test_by_domain_sets_a_separate_cut_in_each_domain():
    results = raid_check.by_domain(make_domain_frame(), fake_scores, fpr=0.05, per_model=10, seed=1)

    assert set(results) == {"books", "news"}
    assert results["news"].machine.rate == 1.0   # in news every model text is above the cut
    assert results["books"].machine.rate == 0.0  # in books none is


def test_by_domain_skips_a_domain_without_clean_human_texts():
    df = make_domain_frame()
    df = df[~((df["domain"] == "books") & (df["model"] == "human"))]

    assert set(raid_check.by_domain(df, fake_scores, 0.05, 10, 1)) == {"news"}


def test_the_domain_report_has_one_row_per_domain_and_a_generator_matrix():
    results = raid_check.by_domain(make_domain_frame(), fake_scores, fpr=0.05, per_model=10, seed=1)

    text = raid_check.format_domains(results, 0.05)

    assert "| news |" in text and "| books |" in text
    assert "| gpt4 | 0% | 100% |" in text  # the matrix: generators in rows, domains in columns (books, news)
