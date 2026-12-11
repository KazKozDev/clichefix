"""Structure tells: triads (rule of three), paragraph-opening connectors, one-line punchline
paragraphs, parallel -ing bullets, question-then-answer.

Triads have vendor data (Pangram: ~19 vs 5 per 10,000 words, about 4x). The rest are grade D.
"""

from __future__ import annotations

import re

from ..models import Match, Signal
from ._text import list_items, paragraphs, sentences, words

MIN_WORDS = 150
_ITEM = r"[A-Za-z'’-]+(?: [A-Za-z'’-]+){0,2}"
TRIAD = re.compile(rf"\b(?P<a>{_ITEM}), (?P<b>{_ITEM}),? (?:and|or) (?P<c>{_ITEM})\b")
# Words that mark a list item as a fragment of a clause, not a rhetorical item
_FUNCTION = frozenset(["a", "an", "the", "to", "of", "in", "on", "at", "for", "with", "by", "from", "as", "that", "which", "this", "these", "those", "it", "its"])
_AUX = frozenset(["is", "are", "was", "were", "be", "been", "has", "have", "had", "will", "would", "can", "could", "do", "does", "did"])
_FILLER_ITEMS = frozenset(["more", "others", "etc", "so on", "the like"])
_EXAMPLE_LEADIN = re.compile(r"(?:such as|including|like|e\.g\.|for example|for instance|namely)\s*$",
                             re.IGNORECASE)
CONNECTORS = ("moreover", "furthermore", "additionally", "in addition", "notably",
              "importantly", "ultimately", "overall")
ANNOUNCE = re.compile(
    r"\b(?:this|the) (?:article|essay|post|guide|piece|section|document)\b[^.]{0,40}\b(?:will |aims? to |explores?|examines?|"
    r"discusses?|covers?|looks? at|outlines?)|\bin this (?:article|essay|post|guide|piece)\b|"
    r"\b(?:let's|let us|we will|we'll|i will|i'll) (?:explore|examine|look|dive|walk|break|discuss|cover)\b|"
    r"\bhere(?:'s| is) (?:what|how|why)\b|\bthree (?:key |main |important )?(?:ways|things|reasons|steps|factors|tips|lessons)\b",
    re.IGNORECASE)
ORDINAL = re.compile(r"^(?:first(?:ly)?|second(?:ly)?|third(?:ly)?|fourth|finally|lastly)\b", re.IGNORECASE)
CLOSING = re.compile(
    r"^(?:in (?:conclusion|summary|short|the end)|to (?:sum up|summari[sz]e|conclude)|overall|ultimately|"
    r"at the end of the day|the (?:key )?takeaway|remember)\b", re.IGNORECASE)
MORAL = re.compile(
    r"^(?:(?:this|that|these|those) (?:shows?|highlights?|underscores?|demonstrates?|reminds?|means|"
    r"is why|makes|ensures|reflects|proves|illustrates)\b|(?:that's|this is) (?:why|how|what)\b|"
    r"(?:in short|in essence|ultimately|after all|by doing so|in doing so|in this way|together|thus|"
    r"therefore|simply put)\b|the (?:key )?(?:takeaway|lesson|result) is\b|it(?:'s| is) (?:all )?about\b)",
    re.IGNORECASE)
QA = re.compile(r"\?\s+(?:Because|Simply|Put simply|The answer is|The reason is)\b")


def _name_like(item: str) -> bool:
    """Proper nouns and tech names: Linux, macOS, PyPI, Python 3."""
    return bool(re.search(r"\d|[a-z][A-Z]", item)) or item[:1].isupper()


def is_rhetorical_triad(text: str, m: re.Match[str]) -> bool:
    """False for lists that are plain enumeration: product names, examples after *such as*,
    clause fragments, *and more*. These dominate technical documentation."""
    items = [m["a"], m["b"], m["c"]]
    last_words = [it.split()[-1].lower() for it in items]
    if any(w in _FUNCTION for w in last_words):
        return False
    if any(set(it.lower().split()) & _AUX for it in items):
        return False
    if m["c"].lower() in _FILLER_ITEMS or m["b"].lower() in _FILLER_ITEMS:
        return False
    if re.search(r"\d|[a-z][A-Z]", " ".join(items)):
        return False
    if _name_like(m["b"]) and _name_like(m["c"]):
        return False
    if re.match(r"(?:such as|including|like|e\.g\.|for example|for instance|namely)\b", m["a"], re.IGNORECASE):
        return False
    return not _EXAMPLE_LEADIN.search(text[max(0, m.start() - 16):m.start()])


def count_triads(text: str) -> int:
    return sum(is_rhetorical_triad(text, m) for m in TRIAD.finditer(text))


def _signal(id_, family, weight, ev, value, threshold, en) -> Signal:
    return Signal(id=id_, category="structural", family=family, weight=weight, evidence=ev,
                  value=round(value, 3), threshold=threshold, explanation_en=en)


def detect(text: str) -> list[Match | Signal]:
    out: list[Match | Signal] = []
    n_words = len(words(text))
    # question-then-answer works on short texts too
    for m in QA.finditer(text):
        out.append(Match(
            marker_id="det-question-then-answer", category="structural", family="drama-devices",
            start=m.start(), end=m.end(), text=m.group(0), weight=2.0,
            explanation_en="Rhetorical question answered at once: artificial drama."))
    if n_words >= MIN_WORDS:
        per_10k = count_triads(text) / n_words * 10_000
        for limit, weight in ((40, 2.0), (25, 1.0)):
            if per_10k >= limit:
                out.append(_signal(
                    "str-triads", "rule-of-three", weight, "B", per_10k, limit,
                    "Many lists of three; about 4x the human rate in Pangram's data."))
                break
    paras = paragraphs(text)
    if len(paras) >= 4:
        opening = sum(p.lower().startswith(CONNECTORS) for p in paras) / len(paras)
        if opening >= 0.3:
            out.append(_signal(
                "str-connector-openers", "connector-openers", 2.0, "D", opening, 0.3,
                "Paragraphs open with connectors (Moreover, Additionally...)."))
    if len(paras) >= 5:
        punch = [p for p in paras if len(words(p)) <= 8 and re.search(r"[.!?]$", p.strip())
                 and len(re.findall(r"[.!?]", p)) <= 1]
        if len(punch) >= 3 and len(punch) / len(paras) >= 0.25:
            out.append(_signal(
                "str-punchline-paragraphs", "drama-devices", 1.0, "D", len(punch) / len(paras), 0.25,
                "Many one-line punchline paragraphs."))
    if len(paras) >= 4:
        announce = bool(ANNOUNCE.search(paras[0]))
        ordinals = {re.sub(r"ly$", "", om.group(0).lower()) for p in paras[1:-1]
                    if (om := ORDINAL.match(p))}
        closing = bool(CLOSING.match(paras[-1]))
        parts = announce + (len(ordinals) >= 3) + closing
        if parts == 3 or (parts == 2 and len(ordinals) >= 3):
            out.append(_signal(
                "str-essay-scheme", "essay-scheme", 2.0 if parts == 3 else 1.0, "D", float(parts), 3,
                "Stock essay scheme: announced topic, ordinal body paragraphs (First, Second, Third), "
                "closing moral."))
    long_paras = [p for p in paras if len(sentences(p)) >= 3]
    if len(long_paras) >= 4:
        morals = sum(bool(MORAL.match(sentences(p)[-1])) for p in long_paras) / len(long_paras)
        for moral_limit, moral_weight in ((0.6, 2.0), (0.4, 1.0)):
            if morals >= moral_limit:
                out.append(_signal(
                    "str-paragraph-morals", "paragraph-morals", moral_weight, "D", morals, moral_limit,
                    "Most paragraphs end in a summing-up sentence (This shows..., Ultimately...): "
                    "a mini-conclusion by template."))
                break
    for run in list_items(text):
        firsts = [it.split()[0].lower() for it in run if it.split()]
        if len(firsts) >= 3 and len(set(firsts)) == 1 and firsts[0].endswith("ing"):
            out.append(_signal(
                "str-parallel-bullets", "rule-of-three", 2.0, "D", float(len(firsts)), 3,
                "List items all start with the same -ing word."))
            break
    return out
