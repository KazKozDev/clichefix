"""Academic DEV fixes from the diagnosis. Holdout2 is read only with a frozen choice."""
import argparse
import sys

from evallib import CORPUS, ROOT, analyze_docs, auc, load_docs

from clichefix import analyze
from clichefix.modes import detect_mode
from clichefix.scoring import FICTION_NOTICEABLE_AT, NOTICEABLE_AT, score_matches

PARTICIPIAL = "syn-participial-clauses"
RICHNESS = "div-rich-vocabulary"
PLAYS = "phr-plays-a-role"
ORDINARY = frozenset({"lex-furthermore", "lex-paramount"})
PARTICIPIAL_MIN = 10.0  # per 1,000 words; the weight-2 band
RICHNESS_MIN = 0.735  # MATTR; drop the 0.72 band
AUC_FLOOR = 0.8196 - 0.005
TARGET_HUMAN = 5
TARGET_MODEL = 44
MAIN_HUMAN = 7
MAIN_MODEL = 68


class Fix:
    """One pre-stated academic rescore. Empty fields leave that part of the score alone."""

    def __init__(self, participial_min=None, richness_min=None, drop=()):
        self.participial_min = participial_min
        self.richness_min = richness_min
        self.drop = frozenset(drop)


def _variant(participial=False, richness=False, plays=False, ordinary=False):
    drop = set()
    if plays:
        drop.add(PLAYS)
    if ordinary:
        drop.update(ORDINARY)
    return Fix(PARTICIPIAL_MIN if participial else None,
               RICHNESS_MIN if richness else None, drop)


# Least change first. Ties in parameter_count take the earlier row.
VARIANTS = {
    "1": _variant(participial=True),
    "2": _variant(richness=True),
    "3": _variant(plays=True),
    "1+2": _variant(participial=True, richness=True),
    "1+3": _variant(participial=True, plays=True),
    "2+3": _variant(richness=True, plays=True),
    "1+2+3": _variant(participial=True, richness=True, plays=True),
    "1+2+3+ordinary": _variant(participial=True, richness=True, plays=True, ordinary=True),
}
ORDER = tuple(VARIANTS)
# Set after the dev decision. --holdout2 reads this and does not choose again.
FROZEN = None
# Academic cut frozen by the cut study. None refuses --holdout2 before any holdout read.
FROZEN_CUT = None
FROZEN_WITH_FIX = False
CUTS = tuple(range(41, 71))


def parameter_count(fix):
    return ((fix.participial_min is not None)
            + (fix.richness_min is not None)
            + (PLAYS in fix.drop)
            + bool(ORDINARY & fix.drop))


def apply_fix(genre, report, fix):
    """Rescore one report. Non-academic text and an empty fix keep report.score."""
    if genre != "academic" or parameter_count(fix) == 0:
        return report.score
    matches = [m for m in report.matches if m.marker_id not in fix.drop]
    signals = []
    for sig in report.signals:
        if (sig.id == PARTICIPIAL and fix.participial_min is not None
                and sig.value < fix.participial_min):
            continue
        if sig.id == RICHNESS and fix.richness_min is not None and sig.value < fix.richness_min:
            continue
        signals.append(sig)
    return score_matches(matches, report.words, signals)[0]


def measure(rows):
    human = [(s, cut) for label, s, cut in rows if label == "human"]
    model = [(s, cut) for label, s, cut in rows if label == "llm"]
    return (sum(s >= cut for s, cut in human), len(human),
            sum(s >= cut for s, cut in model), len(model),
            auc([s for s, _ in model], [s for s, _ in human]))


def passes(target, main):
    """True when both pre-stated gates hold. Denominators must be the dev sizes."""
    th, tnh, tm, tnm, _ = target
    mh, mnh, mm, mnm, ma = main
    if None in (tnh, tnm, mnh, mnm, ma):
        return False
    return (tnh == 50 and th <= TARGET_HUMAN and tnm == 50 and tm >= TARGET_MODEL
            and mnh == 119 and mh <= MAIN_HUMAN and mnm == 133 and mm >= MAIN_MODEL
            and ma >= AUC_FLOOR)


def choose(target, main):
    """Earliest variant in ORDER that passes. None when every variant fails."""
    for name in ORDER:
        if passes(target[name], main[name]):
            return name
    return None


def require_frozen(name):
    """The holdout entry point. Refuses unless `name` is one recorded variant."""
    if name not in VARIANTS:
        raise SystemExit("refusing: no frozen academic fix")
    return VARIANTS[name]


def library_mode(text):
    """Surface detector only. The filename is omitted so a folder name cannot pick the mode."""
    return detect_mode(text, None)


def is_academic_mode(mode):
    return mode == "academic"


def cut_for(mode, academic_cut):
    """Academic cut C, fiction's own cut, or 40. C applies only when the detector said academic."""
    if is_academic_mode(mode):
        return academic_cut
    if mode == "fiction":
        return FICTION_NOTICEABLE_AT
    return NOTICEABLE_AT


def flag_count(rows, academic_cut, structural):
    """Each row is (label, mode, score, structural_score). Mode is the detector's, not a path."""
    human = model = nh = nm = 0
    for label, mode, score, structural_score in rows:
        value = structural_score if structural and is_academic_mode(mode) else score
        hit = value >= cut_for(mode, academic_cut)
        if label == "human":
            nh += 1
            human += hit
        elif label == "llm":
            nm += 1
            model += hit
    return human, nh, model, nm


def cut_passes(target, academic_model, academic_baseline, other, other_baseline):
    """Targeted 5/50 and 44/50. Academic model recall may fall by at most 2. Other rows stay put."""
    th, tnh, tm, tnm = target
    oh, om = other
    bh, bm = other_baseline
    if tnh != 50 or tnm != 50:
        return False
    return (th <= TARGET_HUMAN and tm >= TARGET_MODEL
            and academic_model >= academic_baseline - 2
            and oh == bh and om == bm)


def lowest_cut(alone, combined):
    """Lowest C in 41..70. At that C, the bare cut wins over the structural fix."""
    for cut in CUTS:
        if alone.get(cut):
            return ("alone", cut)
        if combined.get(cut):
            return ("1+2+3", cut)
    return None


def require_cut(cut):
    """Holdout guard. Refuses unless an integer C from the pre-stated range was frozen."""
    if type(cut) is not int or cut not in CUTS:
        raise SystemExit("refusing: no frozen academic cut")
    return cut


def comparison(docs, names):
    if not docs:
        raise ValueError("No matching documents")
    reports = analyze_docs(docs)
    result = {"baseline": _rows(docs, reports, Fix())}
    for name in names:
        result[name] = _rows(docs, reports, VARIANTS[name])
    return result


def _rows(docs, reports, fix):
    rows = []
    for doc, report in zip(docs, reports, strict=True):
        cut = FICTION_NOTICEABLE_AT if doc.mode == "fiction" else NOTICEABLE_AT
        rows.append((doc.label, apply_fix(doc.genre, report, fix), cut))
    return measure(rows)


def display(title, results):
    print(title)
    for name, (h, nh, m, nm, a) in results.items():
        rank = "n/a" if a is None else f"{a:.6f}"
        print(f"{name:18} human {h}/{nh}   model {m}/{nm}   AUC {rank}")


def _scored(doc, detect):
    """Score one text. Academic rows use the detector. Other rows keep the genre mode."""
    mode = library_mode(doc.text) if detect else doc.mode
    if detect:
        report = analyze(doc.text, mode=mode if mode in ("general", "business", "fiction", "social", "docs")
                         else "general")
        base = report.score if mode == doc.mode else analyze(doc.text, mode=doc.mode).score
    else:
        report = analyze(doc.text, mode=doc.mode)
        base = report.score
    fixed = apply_fix("academic", report, VARIANTS["1+2+3"]) if is_academic_mode(mode) else report.score
    return mode, report.score, fixed, base


def run_cuts():
    raise SystemExit(
        "refusing: a cut sweep without a detector does not change scores; "
        "use eval/academic_detect.py"
    )


def run_holdout(cut):
    require_cut(cut)
    from academic_kobak import confirmation_docs

    docs = confirmation_docs(ROOT / "corpus_targeted_holdout2")
    rows = []
    for doc in docs:
        mode, score, fixed, _base = _scored(doc, True)
        rows.append((doc.label, mode, score, fixed))
    flags = flag_count(rows, cut, FROZEN_WITH_FIX)
    label = "1+2+3" if FROZEN_WITH_FIX else "alone"
    print(f"Holdout2 frozen {label} C={cut} human {flags[0]}/{flags[1]} model {flags[2]}/{flags[3]}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cuts", action="store_true",
                        help="refuses: this sweep has no detector; use eval/academic_detect.py")
    parser.add_argument("--holdout2", action="store_true",
                        help="score the frozen cut on corpus_targeted_holdout2; refuses otherwise")
    args = parser.parse_args(argv)
    if args.holdout2:
        run_holdout(FROZEN_CUT)
        return
    if args.cuts:
        run_cuts()
        return
    names = list(ORDER)
    target = comparison(load_docs(ROOT / "corpus_targeted_dev", "dev", "academic"), names)
    main_dev = comparison(load_docs(CORPUS, "dev"), names)
    display("Targeted academic DEV", target)
    display("Main DEV, all genres", main_dev)
    winner = choose({n: target[n] for n in names}, {n: main_dev[n] for n in names})
    print("Decision:", winner or "none passes")
    if FROZEN != winner:
        print("FROZEN constant:", FROZEN)


if __name__ == "__main__":
    sys.exit(main())
