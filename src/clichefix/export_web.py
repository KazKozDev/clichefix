"""`clichefix export-web OUT.html`: a single self-contained page that checks text in the browser.

The dictionary and a JavaScript port of the matcher and the score formula are embedded; the page makes no network
requests (and says so in a Content-Security-Policy). Everything except the optional spaCy grammar analysis, the
classifier, the perplexity probe and `rewrite` (they need models or an API key) is ported: the whole-text detectors, modes,
eras, filters, safe fixes, anti-prompt, comparing two texts, commit-message and source-comment checking.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import __version__
from .antiprompt import build_general
from .dictionary import dictionary_version, load_markers
from .fixer import word_swaps
from .logistic import load_logistic
from .matcher import _regex_for
from .modes import load_modes

_WEB = Path(__file__).parent / "web"
_NOT_JS = re.compile(r"\(\?-i|\(\?s\)|\(\?x\)|\(\?P|\\[AZz]\b")
_UCODE = re.compile(r"\\U([0-9a-fA-F]{8})")


_CASE_SENSITIVE = re.compile(r"^\^\(\?-i:(?P<body>.*)\)(?P<rest>(?:\\s\*)?\$?)$", re.DOTALL)


def to_js_regex(marker) -> tuple[str, bool] | None:
    """(JavaScript pattern, case_sensitive) or None. `^(?-i:X)rest` becomes `^Xrest` compiled without the i flag,
    which is the same thing when `rest` is only `\\s*$`."""
    pat = _regex_for(marker).pattern
    cs = False
    m = _CASE_SENSITIVE.match(pat)
    if m and "(?" not in m["body"].replace("(?:", ""):
        pat, cs = "^" + m["body"] + m["rest"], True
    if _NOT_JS.search(pat):
        return None
    if marker.kind != "regex":  # re.escape writes "\-" and "\ ", which JavaScript's unicode mode rejects
        pat = pat.replace("\\-", "-").replace("\\ ", " ")
    return _UCODE.sub(lambda m: "\\u{" + m.group(1).lstrip("0") + "}", pat), cs


def build_data() -> tuple[dict, list[str]]:
    markers, skipped = [], []
    for m in load_markers():
        conv = to_js_regex(m)
        if conv is None:
            skipped.append(m.id)
            continue
        markers.append({"id": m.id, "category": m.category, "weight": m.weight, "js": conv[0], "cs": conv[1],
                        "why": " ".join(m.explanation_en.split()), "suggestion": m.suggestion,
                        "exclude": list(m.exclude)})
    kept = {m["id"] for m in markers}
    eras = {m.id: list(m.era) for m in load_markers() if m.era and m.id in kept}
    swaps = {k: list(v) for k, v in word_swaps().items() if k in kept}
    return {"markers": markers, "modes": {k: dict(v) for k, v in load_modes().items()}, "eras": eras, "swaps": swaps,
            "antiGeneral": build_general(), "dictionaryVersion": dictionary_version(),
            "logistic": load_logistic()}, skipped


def export(out: Path) -> tuple[int, list[str]]:
    data, skipped = build_data()
    html = (_WEB / "template.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    second = (_WEB / "second_opinion.js").read_text(encoding="utf-8").replace("</", "<\\/")
    logistic_js = (_WEB / "logistic.js").read_text(encoding="utf-8").replace("</", "<\\/")
    verdict_js = (_WEB / "verdict.js").read_text(encoding="utf-8").replace("</", "<\\/")
    for key, val in (("__DICT_VERSION__", dictionary_version()), ("__COUNT__", str(len(data["markers"]))),
                     ("__VERSION__", __version__), ("__DATA__", payload),
                     ("__ENGINE__", (_WEB / "engine.js").read_text(encoding="utf-8")),
                     ("__LOGISTIC__", logistic_js),
                     ("__VERDICT__", verdict_js),
                     ("__SECOND_OPINION__", second)):
        html = html.replace(key, val)
    Path(out).write_text(html, encoding="utf-8")
    return len(data["markers"]), skipped
