"""Prompt sheet for a fresh set: every task goes to all five models, plain variant only."""

import re
import sys
from pathlib import Path

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import make_prompt_sheet
from evallib import PROMPTS

FRESH_2 = PROMPTS / "prompts_fresh_2.yaml"
NAME = re.compile(r"^[a-z0-9-]+__[a-z]+-\d\d__plain$")  # the file-name rule build_meta enforces


def test_each_task_is_asked_of_all_five_models_in_the_plain_variant():
    rows = make_prompt_sheet.build_fresh(FRESH_2)

    stems = [r[0] for r in rows]
    assert len(rows) == len({r[3] for r in rows if r[1] == "gpt"}) * 5
    assert len(set(stems)) == len(stems)
    assert all(NAME.match(s) for s in stems)
    assert {r[1] for r in rows} == {"gpt", "claude", "grok", "gemini", "deepseek"}


def test_every_prompt_ends_with_the_length_request_and_uses_a_new_task_number():
    rows = make_prompt_sheet.build_fresh(FRESH_2)

    assert all(r[3].endswith("Write about 400 words.") for r in rows)
    assert all(int(re.search(r"-(\d\d)__", r[0]).group(1)) >= 21 for r in rows)  # 21 and up: not the main (01-06) or first fresh (11-14) ids


def test_the_second_fresh_set_has_both_genres_of_the_new_human_texts():
    genres = {t["genre"] for t in make_prompt_sheet.load_prompts(FRESH_2)}

    assert genres == {"academic", "fiction"}
