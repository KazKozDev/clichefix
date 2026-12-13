"""Rule-based academic detector. Weights chosen on dev. Holdout stays unread.

The cue rule lives in clichefix.modes (same threshold). This file keeps the cut sweep.
"""
import argparse
import sys

from academic_fix import CUTS, VARIANTS, apply_fix, cut_passes, lowest_cut
from evallib import CORPUS, ROOT, load_docs

from clichefix import analyze
from clichefix.modes import THRESHOLD, cue_counts, is_academic, points
from clichefix.scoring import FICTION_NOTICEABLE_AT, NOTICEABLE_AT

__all__ = ["THRESHOLD", "cue_counts", "is_academic", "points"]

# Set after the dev cut decision. --holdout2 reads these and does not choose again.
FROZEN_CUT = None
FROZEN_WITH_FIX = False


def detector_passes(human, human_n, model, model_n, false_n):
    """Targeted dev at least 45/50 and 45/50, and at most 3 non-academic labels."""
    return (human_n == 50 and model_n == 50 and human >= 45 and model >= 45
            and false_n <= 3)


def false_academic(rows):
    """Rows are (genre, hit) for non-academic texts. Returns (total, counts by genre)."""
    by = {}
    for genre, hit in rows:
        if hit:
            by[genre] = by.get(genre, 0) + 1
    return sum(by.values()), by


def require_cut(cut, with_fix):
    """Holdout guard. Refuses unless an integer C and a bool fix flag were frozen."""
    if type(cut) is not int or cut not in CUTS or type(with_fix) is not bool:
        raise SystemExit("refusing: no frozen academic cut")
    return cut


def cut_for(academic, mode, academic_cut):
    """Cut C only when this detector said academic. Fiction keeps 29. Everything else keeps 40."""
    if academic:
        return academic_cut
    if mode == "fiction":
        return FICTION_NOTICEABLE_AT
    return NOTICEABLE_AT


def flag_rows(rows, academic_cut, structural):
    """Each row is (label, academic, score, structural_score, mode)."""
    human = model = nh = nm = 0
    for label, academic, score, fixed, mode in rows:
        value = fixed if structural and academic else score
        hit = value >= cut_for(academic, mode, academic_cut)
        if label == "human":
            nh += 1
            human += int(hit)
        elif label == "llm":
            nm += 1
            model += int(hit)
    return human, nh, model, nm


def _allowed(path):
    name = path.name
    if "holdout" in name or name.startswith(("corpus_fresh", "corpus_wp")):
        raise SystemExit(f"refusing to read {path}")
    return path


def _scored(doc):
    report = analyze(doc.text, mode=doc.mode)
    academic = is_academic(doc.text)
    fixed = apply_fix("academic", report, VARIANTS["1+2+3"]) if academic else report.score
    return academic, report.score, fixed


def _pair(doc):
    academic, score, fixed = _scored(doc)
    return (doc.label, academic, score, fixed, doc.mode)


def report_detection(targeted, main_docs):
    """Print the pre-stated detector counts. The folder name is not an input."""
    groups = {"human": 0, "llm": 0}
    seen = {"human": 0, "llm": 0}
    for doc in targeted:
        seen[doc.label] = seen.get(doc.label, 0) + 1
        groups[doc.label] += int(is_academic(doc.text))
    fp_rows = []
    academic = {"human": [0, 0], "llm": [0, 0]}
    for doc in main_docs:
        hit = is_academic(doc.text)
        if doc.genre == "academic":
            academic[doc.label][1] += 1
            academic[doc.label][0] += int(hit)
        else:
            fp_rows.append((doc.genre, hit))
    total, by = false_academic(fp_rows)
    print(f"targeted human {groups['human']}/{seen['human']} model {groups['llm']}/{seen['llm']}")
    print("main non-academic false", total, by)
    print(f"main academic human {academic['human'][0]}/{academic['human'][1]}"
          f" model {academic['llm'][0]}/{academic['llm'][1]}")
    ok = detector_passes(groups["human"], seen["human"], groups["llm"], seen["llm"], total)
    print("Detector:", "passes" if ok else "fails")
    return ok


def run_sweep(targeted, main_docs):
    targeted_rows = [_pair(doc) for doc in targeted]
    academic_rows, other_rows = [], []
    base_model = base_n = 0
    for doc in main_docs:
        row = _pair(doc)
        if doc.genre == "academic":
            academic_rows.append(row)
            if doc.label == "llm":
                base_n += 1
                base_model += row[2] >= NOTICEABLE_AT
        else:
            other_rows.append(row)
    plain = [(lab, False, score, score, mode) for lab, _ac, score, _fx, mode in other_rows]
    base_flags = flag_rows(plain, NOTICEABLE_AT, False)
    other_base = (base_flags[0], base_flags[2])
    print(f"main academic baseline model {base_model}/{base_n}")
    print(f"main non-academic baseline human {base_flags[0]}/{base_flags[1]}"
          f" model {base_flags[2]}/{base_flags[3]}")
    alone, combined = {}, {}
    for cut in CUTS:
        t_alone = flag_rows(targeted_rows, cut, False)
        t_fix = flag_rows(targeted_rows, cut, True)
        a_alone = flag_rows(academic_rows, cut, False)
        a_fix = flag_rows(academic_rows, cut, True)
        o_alone = flag_rows(other_rows, cut, False)
        o_fix = flag_rows(other_rows, cut, True)
        alone[cut] = cut_passes(t_alone[:4], a_alone[2], base_model,
                                (o_alone[0], o_alone[2]), other_base)
        combined[cut] = cut_passes(t_fix[:4], a_fix[2], base_model,
                                   (o_fix[0], o_fix[2]), other_base)
        print(f"C {cut:2} alone {t_alone[0]}/{t_alone[1]} {t_alone[2]}/{t_alone[3]}"
              f" main {a_alone[0]}/{a_alone[1]} {a_alone[2]}/{a_alone[3]}"
              f"  fix {t_fix[0]}/{t_fix[1]} {t_fix[2]}/{t_fix[3]}"
              f" main {a_fix[0]}/{a_fix[1]} {a_fix[2]}/{a_fix[3]}")
    return lowest_cut(alone, combined)


def run_holdout(cut, with_fix):
    require_cut(cut, with_fix)
    from academic_kobak import confirmation_docs

    docs = confirmation_docs(ROOT / "corpus_targeted_holdout2")
    rows = [_pair(doc) for doc in docs]
    flags = flag_rows(rows, cut, with_fix)
    label = "1+2+3" if with_fix else "alone"
    print(f"Holdout2 frozen {label} C={cut} human {flags[0]}/{flags[1]} model {flags[2]}/{flags[3]}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--holdout2", action="store_true",
                        help="score the frozen cut on corpus_targeted_holdout2; refuses otherwise")
    args = parser.parse_args(argv)
    if args.holdout2:
        run_holdout(FROZEN_CUT, FROZEN_WITH_FIX)
        return
    targeted = load_docs(_allowed(ROOT / "corpus_targeted_dev"), "dev", "academic")
    main_docs = load_docs(_allowed(CORPUS), "dev")
    if not report_detection(targeted, main_docs):
        print("Sweep: not run")
        print("FROZEN_CUT:", FROZEN_CUT)
        return
    choice = run_sweep(targeted, main_docs)
    print("Decision:", choice or "none passes")
    print("FROZEN_CUT:", FROZEN_CUT)


if __name__ == "__main__":
    sys.exit(main())
