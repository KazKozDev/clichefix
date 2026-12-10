"""Does the anti-prompt work? Compare DeepSeek texts written with and without it for the same task.

    python eval/antiprompt_probe.py

Reads eval/antiprompt_test/messages.json (the exact message sent for each task), the new texts
(deepseek__<id>__antiprompt.txt) and the earlier plain / no_cliches texts from eval/corpus/llm. The anti-prompt for
each task was built from the plain text of the same task, which is the real use: check, then ask again.
"""

from __future__ import annotations

import csv
import json
import re
import statistics as st
from pathlib import Path

from clichefix import analyze

ROOT = Path(__file__).parent
TEST = ROOT / "antiprompt_test"


def banned(message: str) -> list[str]:
    m = re.search(r"Do not use these words and phrases: (.+?)\.\n", message + "\n")
    return re.findall(r"'([^']+)'", m[1]) if m else []


def main() -> int:
    msgs = json.loads((TEST / "messages.json").read_text(encoding="utf-8"))
    rows = []
    for tid, info in msgs.items():
        new = (TEST / f"deepseek__{tid}__antiprompt.txt").read_text(encoding="utf-8")
        plain = (ROOT / "corpus/llm" / f"deepseek__{tid}__plain.txt").read_text(encoding="utf-8")
        generic = ROOT / "corpus/llm" / f"deepseek__{tid}__no_cliches.txt"
        r_new, r_plain = analyze(new, mode="auto"), analyze(plain, mode="auto")
        words = banned(info["msg"])
        low_plain, low_new = plain.lower(), new.lower()
        rows.append({
            "task": tid, "mode": r_new.mode, "plain": r_plain.score, "antiprompt": r_new.score,
            "no_cliches": analyze(generic.read_text(encoding="utf-8"), mode="auto").score if generic.exists() else "",
            "hits_plain": len(r_plain.matches), "hits_antiprompt": len(r_new.matches),
            "banned_words": len(words),
            "banned_in_plain": sum(low_plain.count(w.lower()) for w in words),
            "banned_in_new": sum(low_new.count(w.lower()) for w in words),
            "em_dashes_plain": plain.count("—"), "em_dashes_new": new.count("—"),
            "signals_new": " ".join(s.id for s in r_new.signals if s.weight > 0),
        })
    out = ROOT / "results" / "antiprompt_probe.csv"
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['task']:7s} {r['mode']:9s} plain {r['plain']:3d} -> anti-prompt {r['antiprompt']:3d}"
              f" (no_cliches {r['no_cliches'] or '-':>3})  hits {r['hits_plain']:2d}->{r['hits_antiprompt']:2d}"
              f"  banned words {r['banned_in_plain']}->{r['banned_in_new']}  em dashes {r['em_dashes_plain']}->{r['em_dashes_new']}"
              f"  {r['signals_new']}")
    d = [r["antiprompt"] - r["plain"] for r in rows]
    print(f"\nmean score: plain {st.mean(r['plain'] for r in rows):.1f}, anti-prompt "
          f"{st.mean(r['antiprompt'] for r in rows):.1f}; change per task: mean {st.mean(d):+.1f}, "
          f"median {st.median(d):+.0f}, lower in {sum(x < 0 for x in d)} of {len(d)}")
    core = [r for r in rows if r["no_cliches"] != ""]
    print(f"{len(core)} tasks that also have the generic 'avoid cliches' variant: plain "
          f"{st.mean(r['plain'] for r in core):.1f}, no_cliches {st.mean(r['no_cliches'] for r in core):.1f}, "
          f"anti-prompt {st.mean(r['antiprompt'] for r in core):.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
