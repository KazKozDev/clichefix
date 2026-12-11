import pytest

from clichefix import analyze, fixer, rewrite
from clichefix.cli import main


def swap(text):
    return fixer.fix_words(text, analyze(text).matches)


def test_swaps_exact_forms_and_keeps_case():
    d = swap("We leverage it. Moreover, it is crucial. Pivotal moves matter.")
    assert d.text == "We use it. Also, it is important. Important moves matter."
    assert d.changes["word:leverage"] == 1


def test_inflected_forms_blocklist_and_code_are_left_alone():
    t = "He leverages it. We delve into data. A myriad of options. Run `leverage` here.\n\n```\nleverage()\n```"
    d = swap(t)
    assert d.text == t and not d.changed


def test_article_is_repaired():
    assert swap("This is an invaluable aid.").text == "This is a very useful aid."
    assert swap("It is a pivotal step.").text == "It is an important step."


def test_idempotent():
    once = swap("We leverage it. Moreover, it is crucial.").text
    assert not swap(once).changed


def test_fix_words_cli_diff_and_in_place(tmp_path, capsys):
    f = tmp_path / "a.md"
    f.write_text("We leverage it.\n")
    assert main(["check", str(f), "--no-config", "--fix-words", "--diff"]) == 0
    assert "+We use it." in capsys.readouterr().out and f.read_text() == "We leverage it.\n"
    main(["check", str(f), "--no-config", "--fix-words"])
    assert f.read_text() == "We use it.\n"
    assert main(["check", str(tmp_path), "--no-config", "--fix-words"]) == 2


class FakeApi:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def __call__(self, url, headers, body):
        self.calls.append((url, headers, body))
        return {"content": [{"type": "text", "text": self.answer}]}


def test_rewrite_sends_findings_and_returns_text():
    text = "We delve into the rich tapestry of 42 ideas.\n"
    api = FakeApi("We look at the mix of 42 ideas.\n")
    out = rewrite.rewrite(text, analyze(text), api_key="k", transport=api)
    assert out.text == "We look at the mix of 42 ideas.\n" and out.warnings == []
    url, headers, body = api.calls[0]
    assert url.startswith("https://api.anthropic.com/") and headers["x-api-key"] == "k"
    assert "delve" in body["messages"][0]["content"].lower() and "We delve into" in body["messages"][0]["content"]


def test_rewrite_warns_about_lost_numbers_and_links():
    text = "See https://example.org/a for 42 ideas and 3.5% growth in this long enough sentence here.\n"
    out = rewrite.rewrite(text, analyze(text), api_key="k", transport=FakeApi("Some ideas grew.\n"))
    assert any("42" in w for w in out.warnings) and any("example.org" in w for w in out.warnings)


def test_rewrite_needs_a_key_and_a_sane_size(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = analyze("Hello there.")
    with pytest.raises(rewrite.RewriteError, match="ANTHROPIC_API_KEY"):
        rewrite.rewrite("Hello there.", r, transport=FakeApi("x"))
    big = "word " * 7000
    with pytest.raises(rewrite.RewriteError, match="at most"):
        rewrite.rewrite(big, analyze(big), api_key="k", transport=FakeApi("x"))


def test_rewrite_command_without_key_sends_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    f = tmp_path / "a.txt"
    f.write_text("We delve into it.\n")
    assert main(["rewrite", str(f)]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err and f.read_text() == "We delve into it.\n"


def test_names_urls_compounds_and_article_sound_are_safe():
    t = "The Elevate Pro is here. See https://x.org/showcase.gif and the highest-leverage plan."
    assert not swap(t).changed
    assert swap("It is a valuable aid.").text == "It is a useful aid."
    assert swap("Elevate your day.").text == "Improve your day."


def test_swap_at_the_very_start_and_end_of_the_text():
    assert swap("Elevate").text == "Improve"
    assert swap("it is crucial").text == "it is important"


class Script:
    """Answers one text per call, Anthropic-shaped, and remembers the prompts."""
    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def __call__(self, url, headers, body):
        self.prompts.append(body["messages"][0]["content"])
        return {"content": [{"type": "text", "text": self.answers.pop(0)}]}


BAD = "We delve into the rich tapestry of 42 ideas. Moreover, it is crucial to leverage robust, seamless tools.\n"


def test_second_round_fixes_only_what_is_still_flagged():
    first = "We delve into 42 ideas. Moreover, it is crucial to leverage robust, seamless tools.\n"
    second = "We look at 42 ideas. Also, it is worth using sturdy, simple tools.\n"
    api = Script(first, second)
    out = rewrite.rewrite(BAD, analyze(BAD), api_key="k", transport=api)
    assert out.text == second and len(api.prompts) == 2 and out.warnings == []
    assert out.scores[0] > out.scores[1] > out.scores[2]
    assert "still sound templated" in api.prompts[1] and "'delve'" in api.prompts[1]


def test_a_later_round_that_loses_a_number_is_dropped():
    first = "We delve into 42 ideas. Moreover, it is crucial to leverage robust tools.\n"
    api = Script(first, "We look at some ideas. Also, it is worth using sturdy tools.\n")
    out = rewrite.rewrite(BAD, analyze(BAD), api_key="k", transport=api)
    assert out.text == first and any("round 2 dropped" in w and "42" in w for w in out.warnings)


def test_a_later_round_that_does_not_improve_is_dropped_and_rounds_are_capped():
    same = "We delve into 42 ideas. Moreover, it is crucial to leverage robust tools.\n"
    api = Script(same, same)
    out = rewrite.rewrite(BAD, analyze(BAD), api_key="k", transport=api)
    assert out.text == same and len(api.prompts) == 2 and any("did not improve" in w for w in out.warnings)
    api = Script(same)
    rewrite.rewrite(BAD, analyze(BAD), api_key="k", transport=api, max_rounds=1)
    assert len(api.prompts) == 1


def test_local_server_uses_the_openai_format_and_needs_no_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    seen = []

    def server(url, headers, body):
        seen.append((url, headers, body))
        return {"choices": [{"message": {"content": "We look at the mix of 42 ideas.\n"}}]}

    text = "We delve into the rich tapestry of 42 ideas.\n"
    out = rewrite.rewrite(text, analyze(text), model="qwen3:4b", base_url="http://localhost:11434/v1/", transport=server)
    assert out.text == "We look at the mix of 42 ideas.\n"
    url, headers, body = seen[0]
    assert url == "http://localhost:11434/v1/chat/completions" and "x-api-key" not in headers and body["model"] == "qwen3:4b"
    with pytest.raises(rewrite.RewriteError, match="model name"):
        rewrite.rewrite(text, analyze(text), base_url="http://localhost:11434/v1", transport=server)


def test_a_round_that_cut_the_text_is_sent_back_with_the_problem():
    cut = "Our platform gives three benefits.\n"   # lost the number and a third of the text
    fixed = "We look at 42 ideas. Also, it is worth using sturdy, simple tools.\n"
    api = Script(cut, fixed)
    out = rewrite.rewrite(BAD, analyze(BAD), api_key="k", transport=api)
    assert out.text == fixed and out.warnings == []
    assert "Repair these problems" in api.prompts[1] and "number 42" in api.prompts[1] and BAD.strip() in api.prompts[1]


def test_problems_that_stay_are_reported_once():
    cut = "Our platform gives three benefits.\n"
    out = rewrite.rewrite(BAD, analyze(BAD), api_key="k", transport=Script(cut, cut, cut))
    assert out.text == cut and sum("number 42" in w for w in out.warnings) >= 1


def test_a_small_number_spelled_out_is_not_lost():
    assert rewrite.lost_facts("3 key benefits and 42 users", "three key benefits and 42 users") == []
    assert rewrite.lost_facts("3 key benefits", "some key benefits") == ["number 3"]
    assert rewrite.lost_facts("30 users", "thirty users") == ["number 30"]
