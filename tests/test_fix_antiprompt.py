import json

from clichefix import analyze, antiprompt, fixer
from clichefix.cli import main

DIRTY = ("Hello\u200b world again, soft­hyphen.\n"
         "See https://example.com/a?utm_source=chatgpt.com&id=7&utm_medium=x and "
         "https://example.com/b?utm_source=chatgpt.com#top.\n"
         "Code `a\u200bb` stays.\n```\nkeep this\u200b\n```\n")


def test_fix_removes_invisible_chars_nbsp_and_utm_but_not_code():
    r = fixer.fix(DIRTY)
    assert "\u200b" not in r.text.replace("`a\u200bb`", "").replace("keep this\u200b", "")
    assert "Hello world again, softhyphen." in r.text
    assert "https://example.com/a?id=7 " in r.text and "https://example.com/b#top." in r.text
    assert "`a\u200bb`" in r.text and "keep this\u200b" in r.text  # code untouched
    assert set(r.changes) == {"invisible-characters", "non-breaking-spaces", "utm-parameters"}


def test_fix_is_idempotent_and_leaves_clean_text_alone():
    once = fixer.fix(DIRTY)
    twice = fixer.fix(once.text)
    assert twice.text == once.text and not twice.changed
    assert not fixer.fix("Plain text — with “curly” quotes and a dash.").changed


def test_cli_fix_diff_does_not_write_and_fix_does(tmp_path, capsys):
    f = tmp_path / "a.txt"
    f.write_text(DIRTY, encoding="utf-8")
    assert main(["check", str(f), "--diff"]) == 0
    assert f.read_text(encoding="utf-8") == DIRTY
    assert "utm_source" in capsys.readouterr().out
    main(["check", str(f), "--fix", "--json"])
    assert "utm_source" not in f.read_text(encoding="utf-8")


def test_antiprompt_lists_found_phrases_and_structural_rules():
    text = ("Moreover, we delve into the rich tapestry of ideas — it is not just a tool, but a game-changer.\n\n"
            "- **Fast:** quick\n- **Cheap:** cheap\n\n") * 3
    block = antiprompt.build(analyze(text))
    assert "'delve'" in block and "'rich tapestry'" in block and "'tapestry'" not in block
    assert "bold" in block and "em dashes" in block
    assert antiprompt.build(analyze("The cat sat.")) == ""
    assert "Do not use these words" in antiprompt.build_general(5)


def test_cli_anti_prompt_in_json(tmp_path, capsys):
    f = tmp_path / "a.txt"
    f.write_text("We delve into it. " * 5, encoding="utf-8")
    main(["check", str(f), "--json", "--anti-prompt"])
    assert "delve" in json.loads(capsys.readouterr().out)["anti_prompt"]


def test_check_flags_every_invisible_character_that_fix_removes():
    from clichefix import analyze

    text = "A plain sentence about a meeting on Tuesday. " * 6
    for code in (0x200B, 0x200C, 0x200D, 0x2060, 0x00A0, 0x202F, 0xFEFF, 0x00AD):
        ch = chr(code)
        report = analyze(text.replace("meeting", "meet" + ch + "ing", 1))
        assert "fmt-invisible-unicode" in {m.marker_id for m in report.matches}, hex(code)
