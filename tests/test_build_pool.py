"""Unit tests for eval/build_pool.py — offline, no corpus reads, no network."""

import csv
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import build_pool
import pool_sources
from pool_sources import (
    ARTIFACT_RE,
    ngram_overlap_count,
    normalize_key,
    para_clean,
)

_ARTEFACT_EXAMPLES = [
    ("Bats .", False),
    ("him .", False),
    ("dogs , cats", False),
    ("run ) fast", False),
    ("It cost 3 . 5 dollars", False),
    ("`` So why ? ''", False),
]


def test_no_tokenization_artefacts_after_cleaning():
    # cleaning removes every tokenisation artefact
    for raw, expect_bad in _ARTEFACT_EXAMPLES:
        out = pool_sources.clean_text(raw)
        assert bool(ARTIFACT_RE.search(out)) == expect_bad, (raw, out)


def test_clean_html_unescapes_and_collapses():
    out = pool_sources.strip_tags("<p>He said &quot;hello&quot;, and left.</p>  <br/>")
    assert "&quot;" not in out
    assert "hello" in out
    assert "  " not in out


def test_clip_sentences_whole_sentences_only():
    text = "First sentence here. Second one. Third and last one now."
    out = pool_sources.clip_sentences(text, target_words=2)
    assert out == "First sentence here."
    out = pool_sources.clip_sentences(text, target_words=100)
    assert out == text


def test_word_bounds_reject_out_of_range():
    short = " ".join(["word"] * 200)
    long = " ".join(["word"] * 700)
    mid = " ".join(["word"] * 450)
    assert pool_sources.in_range(short) is False
    assert pool_sources.in_range(long) is False
    assert pool_sources.in_range(mid) is True


def test_normalize_key_overlap_detection():
    text = "Alpha beta gamma " * 30
    assert normalize_key(text) == normalize_key(text + " different tail")
    assert normalize_key(text) != normalize_key("Omega delta epsilon " * 30)


def test_has_overlap_against_known_keys():
    known = {normalize_key("Shared opening phrase here and now")}
    assert pool_sources.has_overlap("Shared opening phrase here and now more text " * 10, known) is True
    assert pool_sources.has_overlap("Completely different opening text here " * 10, known) is False


def test_write_text_lf():
    path = Path("/tmp/build_pool_lf_test.txt")
    build_pool.write_text_lf(path, "line one\nline two")
    data = path.read_bytes()
    assert b"\r" not in data
    assert data == b"line one\nline two\n"
    path.unlink()


def test_mirror_prompt_contains_topic():
    src = {
        "source": "PLOS: https://doi.org/10.1371/journal.x (Some Long Title; Smith et al.), excerpt",
    }
    text = ("Coral bleaching harms reefs. Warm water stresses corals and fish. "
            "Marine reserves may shelter reef habitats from climate damage today.")
    p = pool_sources.mirror_prompt("academic", text, src)
    assert "scientific" in p.lower()
    assert "Smith" not in p and "et al" not in p and "[" not in p
    topic = p.split("on:")[-1].strip().rstrip(".")
    assert 5 <= len(topic.split()) <= 15
    import re as _re
    assert set(topic.split()) <= set(_re.findall(r'[a-z]+', text.lower()))
    p2 = pool_sources.mirror_prompt("fiction", text, {"source": "x"})
    assert "coral bleaching" in p2.lower()


def test_models_spread_evenly():
    rows = [{"file_name": f"slice_{i // 12}/human/f.txt", "genre": "academic"} for i in range(360)]
    out = pool_sources.assign_models(rows)
    counts = {}
    for r in out:
        counts[r["model"]] = counts.get(r["model"], 0) + 1
    assert set(counts) == {"gpt", "claude", "grok", "gemini", "deepseek"}
    assert all(v == 72 for v in counts.values())


def test_prompt_sheet_csv_shape():
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["file_name", "slice", "genre", "model", "prompt"])
    w.writerow(["slice_1/human/academic__plos-x.txt", "1", "academic", "gpt", "Write ..."])
    text = buf.getvalue()
    assert text.endswith("\r\n")
    assert " ," not in text and "``" not in text


# ---------------------------------------------------------------- para_clean tests


def test_para_clean_preserves_paragraphs():
    raw = "First paragraph text here.\n\nSecond paragraph here with more words."
    out = para_clean(raw)
    lines = out.split("\n")
    assert "" in lines  # blank line between paragraphs
    assert "First paragraph text here." in lines
    assert "Second paragraph here with more words." in lines


def test_para_clean_lf_only():
    raw = "Para one.\r\nPara two.\r\n\r\nPara three."
    out = para_clean(raw)
    assert "\r" not in out
    assert "\n" in out


def test_para_clean_heading_on_own_line():
    raw = "# Multi-channel signed distance field generator\n\nThis is a paragraph about the generator."
    out = para_clean(raw)
    lines = out.split("\n")
    assert "# Multi-channel signed distance field generator" in lines


def test_para_clean_list_items_on_own_lines():
    raw = "- First item\n- Second item\n\nParagraph after list."
    out = para_clean(raw)
    lines = out.split("\n")
    assert "- First item" in lines
    assert "- Second item" in lines


def test_para_clean_collapses_whitespace_within_paragraph():
    raw = "Para   with   multiple   spaces.\n\nAnother   para   here."
    out = para_clean(raw)
    lines = [line for line in out.split("\n") if line.strip()]
    assert "  " not in lines[0]
    assert "  " not in lines[1]


def test_para_clean_removes_trailing_whitespace():
    raw = "Para with trailing spaces.   \n\nAnother para.  "
    out = para_clean(raw)
    lines = out.split("\n")
    for line in lines:
        assert line == line.rstrip(), repr(line)


# ---------------------------------------------------------------- ngram overlap tests


def test_ngram_overlap_count_no_overlap():
    prompt = "Write about coral reefs and ocean warming."
    human = "The quick brown fox jumps over the lazy dog."
    assert ngram_overlap_count(prompt, human, n=4) == 0


def test_ngram_overlap_count_detects_overlap():
    prompt = "Write about global warming and ocean acidification."
    human = "Global warming and ocean acidification represent a threat."
    assert ngram_overlap_count(prompt, human, n=4) > 0


def test_ngram_overlap_count_case_insensitive():
    prompt = "Write about Coral Reefs and Ocean Warming"
    human = "coral reefs and ocean warming are threatened"
    assert ngram_overlap_count(prompt, human, n=4) > 0


# ---------------------------------------------------------------- mirror_prompt neutral tests


def test_mirror_prompt_no_citation_brackets():
    src = {"topic": "Global warming and ocean acidification [1]."}
    p = pool_sources.mirror_prompt("academic", "...", src)
    assert "[" not in p and "]" not in p


def test_mirror_prompt_no_long_phrase_copy():
    # academic topic copied from human text's first sentence
    src = {"topic": "Global warming and ocean acidification represent an increasing threat to reef ecosystems"}
    p = pool_sources.mirror_prompt("academic", "Global warming and ocean acidification represent an increasing threat to reef ecosystems. Many studies...", src)
    assert ngram_overlap_count(p, "Global warming and ocean acidification represent an increasing threat to reef ecosystems", n=4) == 0


def test_mirror_prompt_length_range():
    src = {"topic": "coral bleaching"}
    p = pool_sources.mirror_prompt("academic", "...", src)
    words = p.split()
    assert 5 <= len(words) <= 40  # prompt includes genre + length + topic

