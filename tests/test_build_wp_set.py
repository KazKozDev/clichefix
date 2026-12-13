"""Unit tests for eval/build_wp_set.py cleaning and filtering (offline, no corpus reads)."""

import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import build_wp_set
from build_wp_set import clean_text, is_poem, is_valid_story, strip_prompt_prefix, word_count


def test_clean_text_detokenizes_punctuation():
    raw = "Their noses quiver in anticipation . We 're so close"
    out = clean_text(raw)
    assert " ." not in out
    assert " 're" not in out
    assert "anticipation." in out
    assert "We're" in out


def test_clean_text_ptb_quotes_paired():
    raw = "`` So why are we doing this again ? ''"
    assert clean_text(raw) == '"So why are we doing this again?"'


def test_clean_text_hyphen_split():
    raw = "go amb- ition forward"
    assert clean_text(raw) == "go ambition forward"


def test_clean_text_trailing_double_dot():
    raw = "You are a human .."
    assert clean_text(raw) == "You are a human."


def test_no_space_before_punct():
    for raw in ("Bats .", "him .", "It 's", "dogs , cats", "run ) fast"):
        out = clean_text(raw)
        assert not re.search(r" [,.!?;:]", out), (raw, out)


def test_clean_text_nt_contractions():
    raw = "I do n't know why she wo n't come , ca n't you see ?"
    assert clean_text(raw) == "I don't know why she won't come, can't you see?"


def test_clean_text_ellipsis_preserved():
    assert clean_text("wait ... then go") == "wait... then go"


def test_clean_text_decimal_number():
    assert clean_text("It cost 3 . 5 dollars") == "It cost 3.5 dollars"


def test_clean_text_brackets_and_quotes_mixed():
    raw = "He said ( `` really ? '' ) and left ."
    assert clean_text(raw) == 'He said ("really?") and left.'


def test_write_split_csv_at_corpus_root_crlf(tmp_path):
    outdir = tmp_path / "human"
    items = [("A dragon wakes .", "A story about dragons ."), ("Second prompt", "Another .")]
    build_wp_set.write_split(items, 1, outdir)
    csv_path = tmp_path / "human_sources.csv"
    assert csv_path.exists(), "human_sources.csv must sit next to human/, not inside it"
    assert not (outdir / "human_sources.csv").exists()
    data = csv_path.read_bytes()
    assert data.count(b"\r\n") == len(data.splitlines())
    assert b"\n" not in data.replace(b"\r\n", b"")
    with csv_path.open(newline="") as fh:
        rows = list(csv.reader(fh))
    assert rows[0] == ["file", "date", "source", "license", "notes", "writer"]
    assert len(rows) == 3
    assert all(len(r) == 6 for r in rows), "commas inside fields must be quoted"
    assert rows[1][0] == "human/wp-001.txt"
    assert rows[2][0] == "human/wp-002.txt"


def test_prompt_sheet_detokenized_no_trailing_dot(tmp_path, monkeypatch):
    sheet = tmp_path / "wp-prompts.csv"
    monkeypatch.setattr(build_wp_set, "PROMPT_SHEET", sheet)
    prompts = [
        "`` So why are we doing this again ? ''",
        "You are a human ..",
        "A dragon wakes .",
    ]
    dev = [(prompts[i % 3], "story") for i in range(80)]
    hold = [(prompts[i % 3], "story") for i in range(40)]
    n = build_wp_set.write_prompt_sheet(dev, hold)
    assert n == 230
    text = sheet.read_text(encoding="utf-8")
    assert "``" not in text and "''" not in text
    assert not re.search(r" [,.!?;:]", text)
    assert ".." not in text
    # trailing "." of the prompt must not double up before " Write about 450 words."
    assert '"So why are we doing this again?" Write about 450 words.' in text.replace('""', '"')
    assert "?." not in text and "!." not in text
    assert "You are a human. Write about 450 words." in text
    assert "A dragon wakes. Write about 450 words." in text


def test_clean_text_strips_wp_prefix():
    assert clean_text("[ WP ] A dragon wakes") == "A dragon wakes"
    assert clean_text("[WP]A dragon wakes") == "A dragon wakes"


def test_strip_prompt_prefix_variants():
    assert strip_prompt_prefix("[ WP ] hello") == "hello"
    assert strip_prompt_prefix("[WP]hello") == "hello"
    assert strip_prompt_prefix("  [ WP ]  hello  ") == "hello"
    assert strip_prompt_prefix("no prefix") == "no prefix"


def test_is_valid_story_rejects_meta_talk():
    assert not is_valid_story("Edit: fixed typos. A fine tale of dragons " * 40, 450)
    assert not is_valid_story("Thanks for reading! A fine tale " * 60, 450)
    assert not is_valid_story("This is a story [removed] and more " * 40, 450)


def test_is_valid_story_rejects_explicit():
    txt = "A explicit porn sex story with graphic detail " * 40
    assert not is_valid_story(txt, 400)


def test_is_valid_story_rejects_wrong_length():
    assert not is_valid_story("short tale", 10)
    assert not is_valid_story("word " * 700, 700)


def test_is_valid_story_accepts_clean():
    txt = "The dragon woke at dawn and stretched its wings over the quiet valley below. " * 30
    assert is_valid_story(txt, word_count(txt))


def test_is_poem_detects_line_breaks():
    poem = "roses are red\nviolets are blue\nsugar is sweet\nand so are you\n" * 6
    assert is_poem(poem)
    prose = "The dragon woke at dawn. It stretched its wings. The valley was quiet. " * 30
    assert not is_poem(prose)


def test_word_count_bounds():
    assert word_count("one two three") == 3
    assert word_count("") == 0
