"""One firing and one non-firing example for every detector signal.

Each case calls a single detector module directly, so a failure points at one rule.
"""

from itertools import product

import pytest

from clichefix.detectors import human, repetition, rhythm, specificity, structure, syntax, technical


def ids(items):
    return {getattr(i, "id", None) or i.marker_id for i in items}


def unique_words(n, start=0):
    """n distinct alphabetic tokens: no repeated n-grams, no digits, no capitals."""
    letters = "abcdefghijklmnopqrstuvwxyz"
    tokens = ("".join(t) for t in product(letters, repeat=3))
    return [w for _, w in zip(range(start + n), tokens, strict=False)][start:]


def sentence(n, start=0):
    return " ".join(unique_words(n, start)).capitalize() + "."


# ---------------------------------------------------------------- rhythm
def test_rhythm_sentence_length_fires_on_even_sentences():
    text = " ".join(sentence(7, i * 7) for i in range(30))
    assert "rhy-sentence-length" in ids(rhythm.detect(text))


def test_rhythm_sentence_length_quiet_on_varied_sentences():
    lengths = [3, 25, 8, 40, 5, 14, 2, 30, 9, 19, 4, 22]
    text = " ".join(sentence(n, i * 40) for i, n in enumerate(lengths))
    assert "rhy-sentence-length" not in ids(rhythm.detect(text))


def test_rhythm_paragraph_length_fires_on_equal_paragraphs():
    text = "\n\n".join(" ".join(sentence(6, p * 30 + i * 6) for i in range(5)) for p in range(6))
    assert "rhy-paragraph-length" in ids(rhythm.detect(text))


def test_rhythm_paragraph_length_quiet_on_uneven_paragraphs():
    sizes = [1, 9, 3, 14, 2, 7]
    text = "\n\n".join(" ".join(sentence(6, p * 120 + i * 6) for i in range(n))
               for p, n in enumerate(sizes))
    assert "rhy-paragraph-length" not in ids(rhythm.detect(text))


def test_rhythm_ignores_short_texts():
    assert rhythm.detect(" ".join(sentence(7, i * 7) for i in range(5))) == []


# ---------------------------------------------------------------- structure
FILL = " ".join(unique_words(140))


def test_triads_fire_on_many_lists_of_three():
    triads = " ".join(f"We value speed, safety, and clarity{i}." for i in range(1)) + \
        " Fast, cheap, and reliable. Plan, build, and ship. Read, write, and think. Sun, sea, and sand."
    assert "str-triads" in ids(structure.detect(FILL + " " + triads))


def test_triads_quiet_without_lists():
    assert "str-triads" not in ids(structure.detect(FILL + " We value speed. We value safety."))


@pytest.mark.parametrize("text", [
    "We value speed, safety, and clarity.",
    "Save time, reduce risk, and improve code health.",
    "We offer clarity, trust and growth.",
])
def test_rhetorical_triads_are_counted(text):
    assert structure.count_triads(text) == 1


@pytest.mark.parametrize("text", [
    "It works with Linux, macOS and Windows.",            # product names
    "Types such as class, instance, or builtin.",         # examples after a lead-in
    "Free license, pytest is free and open source software.",  # clause fragment
    "Highlighted source code, tracebacks, and more.",     # "and more"
    "Rich terminal content, import and construct a.",     # fragment ending in an article
    "Support for Python 3, PyPI, and pip.",               # digits and tech names
])
def test_technical_enumerations_are_not_triads(text):
    assert structure.count_triads(text) == 0


def test_documentation_with_tech_lists_does_not_fire_str_triads():
    docs = ("Works with Linux, macOS and Windows. Supports JSON, YAML, and TOML. "
            "Types such as list, dict, or tuple. Highlighted code, tracebacks, and more. ") * 4
    assert "str-triads" not in ids(structure.detect(FILL + " " + docs))


INTRO = "In this article, we will explore how small teams grow."
CLOSE = "In conclusion, teams grow by caring."


def body(word):
    return f"{word}, trust matters a great deal for teams that ship software every single week."


def test_essay_scheme_fires_on_announce_ordinals_and_closing():
    text = "\n\n".join([INTRO, body("First"), body("Second"), body("Third"), CLOSE])
    sig = [s for s in structure.detect(text) if getattr(s, "id", "") == "str-essay-scheme"]
    assert sig and sig[0].weight == 2.0


def test_essay_scheme_is_weaker_without_the_announcement():
    text = "\n\n".join(["Teams grow.", body("First"), body("Second"), body("Third"), CLOSE])
    sig = [s for s in structure.detect(text) if getattr(s, "id", "") == "str-essay-scheme"]
    assert sig and sig[0].weight == 1.0


def test_essay_scheme_quiet_without_ordinals_or_with_only_two():
    plain = f"{INTRO}\n\nTeams grow in many ways.\n\nThey also fail.\n\nPlans change.\n\n{CLOSE}"
    two = "\n\n".join([INTRO, body("First"), body("Second"), "Teams also fail.", CLOSE])
    for text in (plain, two):
        assert "str-essay-scheme" not in ids(structure.detect(text))


def _para(last):
    return ("The team reviewed the plan on Monday. Nobody objected to the schedule. " + last)


MORALS = ["This shows how much trust matters.", "Ultimately, it is about people.",
          "That's why clear goals help.", "In short, small steps add up.", "This highlights the need to listen."]


def test_paragraph_morals_fire_when_most_paragraphs_end_in_a_moral():
    text = "\n\n".join(_para(m) for m in MORALS)
    sig = [s for s in structure.detect(text) if getattr(s, "id", "") == "str-paragraph-morals"]
    assert sig and sig[0].weight == 2.0


def test_paragraph_morals_weaker_at_half():
    paras = [_para(m) for m in MORALS[:2]] + [_para("Sales rose in March."), _para("The office moved in May.")]
    sig = [s for s in structure.detect("\n\n".join(paras)) if getattr(s, "id", "") == "str-paragraph-morals"]
    assert sig and sig[0].weight == 1.0


def test_paragraph_morals_quiet_on_plain_endings_or_few_paragraphs():
    plain = "\n\n".join(_para(f"Sales rose in month {i}.") for i in range(5))
    assert "str-paragraph-morals" not in ids(structure.detect(plain))
    assert "str-paragraph-morals" not in ids(structure.detect("\n\n".join(_para(m) for m in MORALS[:3])))


def test_connector_openers_fire():
    paras = ["Moreover, " + sentence(9, 0), "Additionally, " + sentence(9, 20), sentence(9, 40),
             "Furthermore, " + sentence(9, 60), sentence(9, 80)]
    assert "str-connector-openers" in ids(structure.detect("\n\n".join(paras)))


def test_connector_openers_quiet_on_plain_paragraphs():
    paras = [sentence(9, i * 20) for i in range(5)]
    assert "str-connector-openers" not in ids(structure.detect("\n\n".join(paras)))


def test_punchline_paragraphs_fire():
    paras = ["Speed matters.", sentence(30, 0), "Trust wins.", sentence(30, 40), "Simple as that.",
             "Done.", sentence(30, 80)]
    assert "str-punchline-paragraphs" in ids(structure.detect("\n\n".join(paras)))


def test_punchline_paragraphs_quiet_on_long_paragraphs():
    paras = [sentence(30, i * 40) for i in range(6)]
    assert "str-punchline-paragraphs" not in ids(structure.detect("\n\n".join(paras)))


def test_parallel_bullets_fire_on_same_ing_word():
    text = "- Improving speed\n- Improving safety\n- Improving trust\n"
    assert "str-parallel-bullets" in ids(structure.detect(text))


def test_parallel_bullets_quiet_on_varied_starts():
    text = "- Improving speed\n- Reducing cost\n- Building trust\n"
    assert "str-parallel-bullets" not in ids(structure.detect(text))


def test_question_then_answer_fires_and_is_quiet():
    assert "det-question-then-answer" in ids(structure.detect("Why? Because it works."))
    assert "det-question-then-answer" not in ids(structure.detect("Why? Nobody knows."))


# ---------------------------------------------------------------- repetition
def test_negative_parallelism_fires_at_three():
    text = "It's not just fast. It is not only safe. This isn't about speed. Okay."
    assert "rep-negative-parallelism" in ids(repetition.detect(text))


def test_negative_parallelism_quiet_at_two():
    text = "It's not just fast. It is not only safe. Okay."
    assert "rep-negative-parallelism" not in ids(repetition.detect(text))


def test_repeated_phrases_fire():
    phrase = "quarterly planning review meetings improve team alignment"
    chunks = []
    for i in range(3):
        chunks += [phrase] + unique_words(60, i * 60)
    assert "rep-phrases" in ids(repetition.detect(" ".join(chunks)))


def test_repeated_phrases_quiet_on_unique_text():
    assert repetition.detect(" ".join(unique_words(260))) == []


# ---------------------------------------------------------------- specificity
def test_low_concreteness_fires_on_generalities():
    assert "spe-low-concreteness" in ids(specificity.detect(" ".join(sentence(12, i * 12) for i in range(20))))


def test_low_concreteness_quiet_with_numbers_and_names():
    text = " ".join(sentence(12, i * 12) for i in range(20)) + " In 2019 we hired 40 people in Berlin and 12 in Madrid."
    assert specificity.detect(text) == []


# ---------------------------------------------------------------- technical
def test_em_dash_density_fires_and_scales_weight():
    light = (" ".join(unique_words(15)) + " — ") * 12  # about 12 per 190 words
    heavy = (" ".join(unique_words(6)) + " — ") * 40
    assert "tec-em-dash-density" in ids(technical.detect(light))
    weights = [s.weight for s in technical.detect(heavy) if s.id == "tec-em-dash-density"]
    assert weights and weights[0] >= 3.0


def test_em_dash_density_quiet_on_plain_text():
    assert "tec-em-dash-density" not in ids(technical.detect(" ".join(unique_words(300))))


def test_em_dash_density_needs_at_least_three_dashes():
    one = " ".join(unique_words(300)) + " — once"
    two = " ".join(unique_words(160)) + " — one — two"
    assert technical.detect(one) == [] and technical.detect(two) == []


def test_mixed_quotes_fire_only_when_mixed():
    mixed = 'He said "yes" and then “no”. ' + FILL
    straight = 'He said "yes" and then "no". ' + FILL
    assert "tec-mixed-quotes" in ids(technical.detect(mixed))
    assert "tec-mixed-quotes" not in ids(technical.detect(straight))


def test_title_case_headings_fire_and_sentence_case_is_quiet():
    title = "# How To Build A Strong Team\n## Why Clear Goals Matter Most\n## Where Good Habits Begin\n"
    plain = "# How to build a strong team\n## Why clear goals matter most\n## Where good habits begin\n"
    assert "tec-title-case-headings" in ids(technical.detect(title + FILL))
    assert "tec-title-case-headings" not in ids(technical.detect(plain + FILL))


# ---------------------------------------------------------------- syntax
def test_participial_clauses_fire():
    text = FILL + " It grew fast, highlighting demand. It shipped, ensuring trust. It held, showing resolve."
    assert "syn-participial-clauses" in ids(syntax.detect(text + " " + " ".join(unique_words(60, 200))))


def test_participial_clauses_quiet_without_them():
    assert syntax.detect(FILL + " " + " ".join(unique_words(80, 300))) == []


def test_participial_exceptions_are_not_counted():
    text = FILL + " " + " ".join(unique_words(80, 300)) + \
        " Costs rose, including tax. It ended, according to staff. It ran, following plan."
    assert syntax.detect(text) == []


# ---------------------------------------------------------------- human counter-signal
def test_plain_constructions_give_negative_signal():
    items = human.detect(FILL + " It is very likely, perhaps even certain, in order to win.")
    assert [s.weight for s in items] == [-1.0]


def test_no_plain_constructions_no_signal():
    assert human.detect(FILL) == []


@pytest.mark.parametrize("module", [rhythm, structure, repetition, specificity, technical, syntax, human])
def test_every_detector_returns_nothing_for_empty_text(module):
    assert module.detect("") == []
