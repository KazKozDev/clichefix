"""Academic DEV comparison using the cached Kobak abstract counts and style annotations."""
import argparse
import csv
import gzip
import re
from dataclasses import dataclass, replace

from evallib import CORPUS, ROOT, Doc, analyze_docs, auc, load_docs

from clichefix.dictionary import load_markers
from clichefix.scoring import FICTION_NOTICEABLE_AT, NOTICEABLE_AT, score_matches

CACHE = ROOT / "results/cache_targeted/kobak-llm-excess-vocab"
YEARS = ("2019", "2020", "2021", "2024")  # pre-2022 pool vs 2024
COMMON = .001  # share of those earlier abstracts
STRONG_RATIO = 1.5  # 2024 rate / earlier rate, style words only


@dataclass(frozen=True)
class Rule:
    ordinary: float = 1
    strong: float = 1
    min_support: int = 0
    unsupported: float = 1
    per: int = 0  # if set, phrase/structure stay full only at this many words per strong word

    def discount(self, hits, words):
        if self.per:
            if words > 0 and hits * self.per >= words:
                return 1
            return self.unsupported
        if hits < self.min_support:
            return self.unsupported
        return 1


# Selection order, least change first. No grid search.
VARIANTS = {
    "baseline": Rule(),
    "half": Rule(.5),
    "zero": Rule(0),
    "boost": Rule(0, 2),
    "density-1": Rule(per=100, unsupported=.5),
    "one-half": Rule(0, 2, 1, .5),
    "two-half": Rule(0, 2, 2, .5),
    "two-zero": Rule(0, 2, 2, 0),
}


def prevalence(counts, totals):
    earlier = sum(counts[:-1]) / sum(totals[:-1])
    return earlier, (counts[-1] / totals[-1] / earlier if earlier else None)


def evidence_for(forms):
    styles, excess = set(), set()
    with (CACHE / "excess_words.csv").open(newline="") as fh:
        for row in csv.DictReader(fh):
            excess.add(row["word"])
            if row["type"] == "style":
                styles.add(row["word"])
    wanted = forms | styles
    counts = {}
    with gzip.open(CACHE / "yearly-counts.csv.gz", "rt", newline="") as fh:
        for row in csv.DictReader(fh):
            if row["word"] in wanted or not row["word"]:
                counts[row["word"]] = [int(row[y]) for y in YEARS]
    totals = counts.pop("")
    return {w: prevalence(values, totals) for w, values in counts.items()}, styles, excess


def is_strong(form, evidence, styles):
    _, ratio = evidence.get(form, (0, None))
    return form in styles and ratio is not None and ratio >= STRONG_RATIO


def word_factor(text, evidence, styles, rule, excess=None):
    word = text.casefold()
    protected = styles if excess is None else excess
    if is_strong(word, evidence, styles):
        return rule.strong
    if word not in protected and evidence.get(word, (0, None))[0] >= COMMON:
        return rule.ordinary
    return 1


def support(text, strong):
    return len(strong.intersection(re.findall(r"\b[a-z]+\b", text.lower())))


def adjust(genre, report, evidence, styles, word_ids, hits, rule, excess=None):
    if genre != "academic" or rule == VARIANTS["baseline"]:
        return report.score
    discount = rule.discount(hits, report.words)
    matches = []
    for m in report.matches:
        factor = 1
        if m.marker_id in word_ids:
            factor = word_factor(m.text, evidence, styles, rule, excess)
        elif m.weight > 0 and m.category in ("phrasal", "structural"):
            factor = discount
        matches.append(replace(m, weight=m.weight * factor))
    signals = [replace(s, weight=s.weight * discount)
               if s.weight > 0 and s.category in ("phrasal", "structural") else s
               for s in report.signals]
    return score_matches(matches, report.words, signals)[0]


def measure(rows):
    human = [(s, cut) for label, s, cut in rows if label == "human"]
    model = [(s, cut) for label, s, cut in rows if label == "llm"]
    return (sum(s >= cut for s, cut in human), len(human),
            sum(s >= cut for s, cut in model), len(model),
            auc([s for s, _ in model], [s for s, _ in human]))


def comparison(docs, names):
    if not docs:
        raise ValueError("No matching documents")
    reports = analyze_docs(docs)
    word_ids = {m.id for m in load_markers() if m.kind == "word"}
    forms = {m.text.casefold() for d, r in zip(docs, reports, strict=True)
             if d.genre == "academic" for m in r.matches if m.marker_id in word_ids}
    evidence, styles, excess = evidence_for(forms)
    strong = {w for w in styles if is_strong(w, evidence, styles)}
    hits = [support(d.text, strong) if d.genre == "academic" else 0 for d in docs]
    result = {}
    for name in names:
        rows = []
        for doc, report, n in zip(docs, reports, hits, strict=True):
            score = adjust(doc.genre, report, evidence, styles, word_ids, n, VARIANTS[name], excess)
            cut = FICTION_NOTICEABLE_AT if doc.mode == "fiction" else NOTICEABLE_AT
            rows.append((doc.label, score, cut))
        result[name] = measure(rows)
    return result


def display(results):
    for name, (h, nh, m, nm, a) in results.items():
        rank = f"{a:.6f}" if a is not None else "n/a"
        print(f"{name:10} human {h}/{nh}   model {f'{m}/{nm}' if nm else 'n/a'}   AUC {rank}")


def passes(target, main, baseline):
    h, nh, m, nm, _ = target
    return (nh > 0 and nm > 0 and 10*h <= nh and 100*m >= 85*nm
            and main[0] <= baseline[0] and main[2] >= baseline[2] and main[4] >= baseline[4])


def confirmation_docs(folder):
    # The human collector writes human_sources.csv. Accept a completed meta.csv when available.
    if (folder / "meta.csv").is_file():
        docs = load_docs(folder, split="all", genre="academic")
    else:
        with (folder / "human_sources.csv").open(newline="") as fh:
            files = [r["file"] for r in csv.DictReader(fh)]
        docs = [Doc(file=f, label="human", genre="academic", text=(folder / f).read_text())
                for f in files if f.startswith("human/academic__")]
        for p in sorted((folder / "llm").glob("*__aca-*__*.txt")):
            docs.append(Doc(file=f"llm/{p.name}", label="llm", genre="academic", text=p.read_text()))
    if len({d.file for d in docs if d.label == "human"}) != 40 or len({d.file for d in docs}) != len(docs):
        raise ValueError("Expected 40 distinct academic human introductions and unique file names")
    return docs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm", choices=VARIANTS, help="evaluate the recorded choice on holdout2")
    args = parser.parse_args()
    if args.confirm:
        fixed = list(dict.fromkeys(("baseline", args.confirm)))
        display(comparison(confirmation_docs(ROOT / "corpus_targeted_holdout2"), fixed))
        return
    target = comparison(load_docs(ROOT / "corpus_targeted_dev", "dev", "academic"), VARIANTS)
    main_dev = comparison(load_docs(CORPUS, "dev"), VARIANTS)
    print("Targeted academic DEV")
    display(target)
    print("Main DEV, all genres")
    display(main_dev)
    winner = next((name for name in VARIANTS if name != "baseline"
                   and passes(target[name], main_dev[name], main_dev["baseline"])), None)
    print("Decision:", winner or "none passes")


if __name__ == "__main__":
    main()
