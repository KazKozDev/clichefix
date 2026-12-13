"""DEV candidate comparisons or a single explicit, frozen holdout evaluation."""
import argparse
import re
from collections import Counter
from dataclasses import replace
from statistics import mean, median

from evallib import CORPUS, ROOT, analyze_docs, auc, fpr_cut, load_docs

from clichefix import analyze
from clichefix.scoring import score_matches

ACADEMIC_IDS = {
    "lex-furthermore", "lex-valuable", "phr-plays-a-role", "lex-pivotal", "lex-paramount",
}
BRACKET = r"\[\s*\d+(?:\s*[,;–—-]\s*\d+)*\s*\]"
CITATIONS = re.compile(r"[ \t]*" + BRACKET + r"(?:[ \t]*[,;–—-]?[ \t]*" + BRACKET + r")*")
# Final editorial paragraphs audited against DEV endings, including menus of suggestions.
OFFER = re.compile(
    r"^(?:to (?:develop|further develop|take|expand|continue)\b|continue (?:developing|this scene)"
    r"|(?:where|how) would you like to |options to continue |add a sharper research gap"
    r"|make the research gap more specific|i cited only|notes?: i left|this runs to about"
    r"|i left (?:bracketed|the citations)|the citations are |citation placeholders are"
    r"|the bracketed numbers are placeholders|i wrote this without searching"
    r"|note: this introduction is written generically)", re.IGNORECASE,
)


def strip_offer(text):
    body, separator, last = text.rstrip().rpartition("\n\n")
    return body.rstrip() if separator and OFFER.match(last.lstrip()) else text


def strip_citations(text):
    return CITATIONS.sub("", text)


def academic_score(report, factor):
    matches = [replace(m, weight=m.weight * factor) if m.marker_id in ACADEMIC_IDS else m
               for m in report.matches]
    return score_matches(matches, report.words, report.signals)[0]


def fiction_cut(target_human, main_human):
    """Lowest inclusive integer cutoff satisfying both false-positive constraints."""
    # Lowering the threshold may not add any main human positives.
    main_floor = max((s + 1 for s in main_human if s < 40), default=0)
    return max(int(fpr_cut(target_human, .05)) + 1, main_floor)


def load(corpus, split):
    docs = load_docs(corpus, split=split)
    return list(zip(docs, analyze_docs(docs), strict=True))


def metrics(rows, factor=1, cut=40):
    scores = {"human": [], "llm": []}
    flagged = Counter()
    for doc, report in rows:
        score = report.score
        if doc.genre == "academic" and factor != 1:
            score = academic_score(report, factor)
        scores[doc.label].append(score)
        flagged[doc.label] += score >= (cut if doc.genre == "fiction" else 40)
    human, llm = scores.values()
    return (flagged["human"], len(human), flagged["llm"], len(llm), auc(llm, human),
            mean(human), median(human), mean(llm), median(llm))


def show(label, rows, factor=1, cut=40):
    h, nh, m, nm, a, hm, hd, mm, md = metrics(rows, factor, cut)
    print(f"{label:30} {h}/{nh} {m}/{nm} {a:.6f} {hm:.2f}/{hd:g} {mm:.2f}/{md:g}")


def subset(rows, genre):
    return [(doc, report) for doc, report in rows if doc.genre == genre]


def sensitivities(rows):
    for name in ("offers", "citations"):
        changed = []
        sample = []
        for doc, report in rows:
            text = doc.text
            if name == "offers" and doc.label == "llm":
                text = strip_offer(text)
            if name == "citations" and doc.label == "human" and doc.genre == "academic":
                text = strip_citations(text)
            if text != doc.text:
                changed.append(doc.file)
                report = analyze(text, mode=doc.mode)
            sample.append((doc, report))
        show(f"{name} ({len(changed)} changed)", sample)


def dev():
    target = load(ROOT / "corpus_targeted_dev", "dev")
    main = load(CORPUS, "dev")
    for genre in ("academic", "fiction"):
        sample = subset(target, genre)
        reference = subset(main, genre)
        print(f"\n{genre}: human flags, model flags, AUC, human mean/median, model mean/median")
        show("target baseline", sample)
        sensitivities(sample)
        tops = Counter()
        for doc, report in sample:
            if doc.label == "human":
                tops.update(report.contributions)
        print("human density sums", [(k, round(v, 2)) for k, v in tops.most_common(8)])
        if genre == "academic":
            candidates = [(f, 40) for f in (1, .5, 0)]
        else:
            human = [r.score for d, r in sample if d.label == "human"]
            main_human = [r.score for d, r in reference if d.label == "human"]
            cuts = [40, fiction_cut(human, []), fiction_cut(human, main_human)]
            candidates = [(1, c) for c in dict.fromkeys(cuts)]
        for factor, cut in candidates:
            print("factor", factor, "fiction cutoff", cut)
            show("target", sample, factor, cut)
            show("main genre", reference, factor, cut)
            show("main all", main, factor, cut)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--holdout", action="store_true")
    parser.add_argument("--academic-factor", type=float, choices=(0, .5, 1))
    parser.add_argument("--fiction-cut", type=int, choices=range(101), metavar="0..100")
    args = parser.parse_args()
    if args.holdout:
        if args.academic_factor is None or args.fiction_cut is None:
            parser.error("holdout requires both frozen parameters")
        rows = load(ROOT / "corpus_targeted_holdout", "holdout")
        for genre in ("academic", "fiction"):
            sample = subset(rows, genre)
            show(genre + " baseline", sample)
            show(genre + " frozen", sample, args.academic_factor, args.fiction_cut)
    elif args.academic_factor is not None or args.fiction_cut is not None:
        parser.error("parameter overrides are for frozen evaluation only")
    else:
        dev()


if __name__ == "__main__":
    main()
