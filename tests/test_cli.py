import json

from clichefix.cli import main


def test_json_output(tmp_path, capsys):
    f = tmp_path / "t.txt"
    f.write_text("It's important to note that this underscores the point.")
    assert main(["check", str(f), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["matches"] and "score" in data


def test_fail_above_sets_exit_code(tmp_path):
    f = tmp_path / "t.txt"
    f.write_text("Certainly! Here's a tapestry. Great question! I hope this helps!")
    assert main(["check", str(f), "--fail-above", "0"]) == 1
