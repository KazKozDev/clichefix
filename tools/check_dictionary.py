"""Find markers that duplicate each other (plan 6.1).

    python tools/check_dictionary.py [--dictionary DIR] [--strict]

Two checks, both on the bundled dictionary (plus an extra folder if given):
1. exact duplicates: the same kind and pattern under two ids;
2. overlaps: run every marker's `example` through the whole dictionary; any *other* marker that matches the same
   words is a candidate duplicate or a double count (the score adds both). Pairs are listed with their weights.

Overlaps are often deliberate (a general word and a specific phrase). The list is for a person to read; only
exact duplicates fail with --strict.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

from clichefix.dictionary import load_markers
from clichefix.matcher import find_matches


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dictionary", type=Path, help="extra folder with marker YAML files")
    ap.add_argument("--strict", action="store_true", help="exit 1 if there are exact duplicates")
    args = ap.parse_args()
    markers = load_markers(args.dictionary)
    by_id = {m.id: m for m in markers}

    seen: dict[tuple[str, str], list[str]] = defaultdict(list)
    for m in markers:
        seen[(m.kind, m.pattern.lower())].append(m.id)
    exact = [ids for ids in seen.values() if len(ids) > 1]
    print(f"{len(markers)} markers, {len(exact)} exact duplicate group(s)")
    for ids in exact:
        print("  same pattern:", ", ".join(ids))

    pairs: dict[frozenset[str], str] = {}
    for m in markers:
        if m.kind == "regex" and not m.example:
            continue
        for hit in find_matches(m.example, markers):
            if hit.marker_id == m.id:
                continue
            own = [h for h in find_matches(m.example, [m])]
            if any(h.start < hit.end and hit.start < h.end for h in own):
                pairs[frozenset((m.id, hit.marker_id))] = m.example
    rows = []
    for key, example in pairs.items():
        a, b = sorted(key)
        ma, mb = by_id[a], by_id[b]
        rows.append((ma.family != mb.family, a, b, example, ma.weight, mb.weight, ma.family, mb.family))
    rows.sort()
    print(f"\n{len(rows)} overlapping pair(s) (both fire on the same words of an example):")
    for cross, a, b, example, wa, wb, fa, fb in rows:
        note = f"families {fa} / {fb}" if cross else f"family {fa}"
        print(f"  {a} (w{wa}) + {b} (w{wb})  [{note}]  e.g. {example!r}")
    return 1 if args.strict and exact else 0


if __name__ == "__main__":
    sys.exit(main())
