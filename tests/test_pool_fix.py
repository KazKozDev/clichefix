"""Tests for the pool data fix: docs structure, curly detok, neutral topics."""

import sys
from pathlib import Path

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import pool_sources as p


def test_clean_readme_headings_own_lines():
    raw = "# Title words here\nSome intro paragraph text here.\n\n## Section one\nBody text here."
    out = p.clean_readme(raw)
    lines = out.split("\n")
    assert lines[0] == "# Title words here"
    assert "" in lines
    assert "## Section one" in lines
    body = lines[lines.index("## Section one") + 2]
    assert body == "Body text here."


def test_clean_readme_lists_badges_fences():
    raw = ("# T\nIntro.\n\n- item one\n- item two\n\n```python\ncode()\n```\n\n"
           "[badge]: https://img.shields.io/x.png\n[npm]: https://example.com/a\n\n"
           "Text with ![alt](https://example.com/i.png) image and <b>html</b>.")
    out = p.clean_readme(raw)
    assert "- item one\n- item two" in out
    assert "code()" not in out
    assert "img.shields.io" not in out and "example.com" not in out
    assert "<b>" not in out
    assert "![alt]" not in out
    assert "Text with image and html." in out


def test_clean_readme_drops_setext_and_rules():
    raw = "Torchreid\n===========\nBody here.\n\n---\n\nNext block."
    out = p.clean_readme(raw)
    assert "===========" not in out
    first = out.split("\n")[0]
    assert first == "# Torchreid"


def test_detokenize_fiction_curly():
    assert p.detokenize_fiction("they don ’ t go") == "they don’t go"
    assert p.detokenize_fiction("I ’ m here") == "I’m here"
    assert p.detokenize_fiction("“ Hello ” she said") == "“Hello” she said"
    assert p.detokenize_fiction("‘ quoted ’ text") == "‘quoted’ text"


def test_detokenize_fiction_keeps_prose():
    out = p.detokenize_fiction("He said “hi”. It ’ s fine.")
    assert out == "He said “hi”. It’s fine."


def test_make_topic_shape():
    text = ("Coral bleaching events damage reefs. Thermal stress harms corals. "
            "Scientists design marine reserves to protect reef ecosystems from climate change.")
    topic = p.make_topic(text)
    words = topic.split()
    assert 5 <= len(words) <= 15
    assert "[" not in topic and "et al" not in topic
    assert len(words[-1]) > 2
    low = text.lower().split()
    grams = {tuple(low[i:i + 4]) for i in range(len(low) - 3)}
    assert not any(tuple(words[i:i + 4]) in grams for i in range(len(words) - 3))


def test_make_topic_deterministic_and_plain():
    text = ("The quick brown fox jumps over fences. Foxes jump nightly. "
            "Brown foxes leap fences under moonlight while dogs sleep quietly.")
    assert p.make_topic(text) == p.make_topic(text)
    assert all(w.isalpha() for w in p.make_topic(text).split())


def test_mirror_prompt_no_title_no_authors():
    src = {"topic": "Surviving Coral Bleaching Events",
           "source": "PLOS: https://doi.org/10.1/x (Some Long Title Here; Jane Doe et al.)"}
    text = ("Coral bleaching harms reefs around tropical islands. Warm water stresses "
            "corals and fish habitats. Reserves may shelter vulnerable reef communities.")
    prompt = p.mirror_prompt("academic", text, src)
    assert "et al" not in prompt and "Doe" not in prompt and "[" not in prompt
    topic = prompt.split("on:")[-1].strip().rstrip(".")
    assert 5 <= len(topic.split()) <= 15


def test_english_filter():
    en = ("The project provides tools for building web applications. "
          "Developers use the library every day because it is fast and reliable.")
    ko = "이곳은 신입 혹은 주니어 개발자에게 필요한 지식을 정리하는 공간입니다. 면접을 준비하는데 도움이 되기를 바랍니다."
    pt = "Repositório original com exemplos de código limpo em JavaScript para desenvolvedores iniciantes aprenderem."
    assert p.english_share(en) >= 0.08
    assert p.english_share(ko) < 0.08
    assert p.english_share(pt) < 0.08
    assert p.is_english(en) and not p.is_english(ko) and not p.is_english(pt)
