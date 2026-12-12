"""Building the second fresh human set from PLOS articles and Gutenberg books. Pure text handling, no download."""

import sys
from pathlib import Path

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import build_fresh_human as bfh


def test_clip_stops_after_the_sentence_that_reaches_the_target():
    text = "One two three. Four five six. Seven eight nine. Ten eleven twelve."

    assert bfh.clip(text, target_words=5) == "One two three. Four five six."


def test_clip_joins_line_breaks_and_keeps_a_short_text_whole():
    assert bfh.clip("Short\ntext here.", target_words=100) == "Short text here."


def _doc(doc_id: str, intro_words: int) -> dict:
    sentence = "Words come in sentences like this one. "
    return {"id": doc_id, "title_display": f"Title {doc_id}", "author_display": ["A. Author", "B. Writer"],
            "publication_date": "2019-10-31T00:00:00Z", "introduction": sentence * (intro_words // 7)}


def test_plos_picks_long_enough_introductions_and_skips_known_articles():
    docs = [_doc("10.1371/journal.pone.0000001", 600), _doc("10.1371/journal.pone.0000002", 100),
            _doc("10.1371/journal.pone.0000003", 600)]

    picked = bfh.plos_excerpts(docs, known={"10.1371/journal.pone.0000003"}, n=5)

    assert [p.doi for p in picked] == ["10.1371/journal.pone.0000001"]
    assert picked[0].file == "academic__plos-journal-pone-0000001.txt"
    assert 400 <= len(picked[0].text.split()) <= 600


def test_plos_stops_at_n_and_accepts_an_introduction_given_as_a_list():
    docs = [_doc(f"10.1371/journal.pone.000000{i}", 600) for i in range(1, 5)]
    docs[0]["introduction"] = [docs[0]["introduction"]]

    assert len(bfh.plos_excerpts(docs, known=set(), n=2)) == 2


def test_the_source_row_names_the_article_and_the_licence():
    doc = _doc("10.1371/journal.pone.0000001", 600)

    row = bfh.plos_excerpts([doc], known=set(), n=1)[0].source

    assert "https://doi.org/10.1371/journal.pone.0000001" in row["source"]
    assert row["license"] == "CC BY 4.0" and row["writer"] == "native"
    assert row["date"] == "2019-10-31"
