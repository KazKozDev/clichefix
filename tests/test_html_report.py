from clichefix import analyze
from clichefix.cli import main
from clichefix.report.html import render_html

TEXT = "We delve into the rich tapestry of ideas, and it is <b>not</b> just a tool, but a game-changer. " * 4


def test_every_match_is_highlighted_once_with_a_tooltip_and_text_is_escaped():
    r = analyze(TEXT)
    page = render_html(TEXT, r)
    assert page.count("<mark id=") >= 3
    assert "title=" in page and "&lt;b&gt;not&lt;/b&gt;" in page and "<b>not</b>" not in page
    assert "Whole-text findings" in page and "not an AI detector" in page


def test_overlapping_matches_do_not_break_the_markup():
    page = render_html(TEXT, analyze(TEXT))
    assert page.count("<mark") == page.count("</mark>")


def test_cli_writes_html(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text(TEXT, encoding="utf-8")
    out = tmp_path / "r.html"
    main(["check", str(f), "--html", str(out)])
    assert out.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
