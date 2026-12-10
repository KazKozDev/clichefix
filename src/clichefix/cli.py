"""Command line: clichefix check FILE [--json] [--fail-above N]."""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from dataclasses import asdict
from pathlib import Path

from . import antiprompt, fixer
from .api import analyze
from .config import Config, ConfigError, find_config, load_config
from .detectors.classifier import ClassifierUnavailable
from .detectors.grammar import GrammarUnavailable
from .models import CATEGORIES
from .modes import load_modes
from .report.html import render_html
from .report.jsonout import envelope, to_dict
from .report.terminal import render_terminal
from .scoring import SHORT_TEXT_WORDS

NOTE = ("clichefix shows where text sounds like typical LLM output. "
        "It cannot tell who wrote it.")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="clichefix", description=NOTE)
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check", help="analyze a file or stdin")
    c.add_argument("paths", nargs="*", metavar="PATH",
                   help="a text file, a folder, or several of them (table, worst first); omit to read stdin")
    c.add_argument("--json", action="store_true", help="machine-readable output")
    c.add_argument("--fail-above", type=int, metavar="N", help="exit 1 if score > N (for CI)")
    c.add_argument("--mode", default=None, choices=[*load_modes(), "auto"],
                   help="text type: weights per category (docs lowers Markdown markers); "
                        "auto guesses it from the text; default: config file, else general")
    c.add_argument("--era", metavar="ERA|DATE",
                   help="model era of the text (gpt4, gpt4o, gpt5, gpt6) or a date like 2025-03: "
                        "markers typical of other eras count less")
    c.add_argument("--no-detectors", action="store_true",
                   help="dictionary markers only; skip whole-text detectors")
    c.add_argument("--grammar", action="store_true",
                   help="grammar analysis with spaCy (pip install 'clichefix[nlp]' and a model)")
    c.add_argument("--grammar-model", metavar="NAME", help="spaCy model for --grammar (implies it)")
    c.add_argument("--classifier", action="store_true",
                   help="also report a ready-made AI-text classifier's estimate (does not change the score; "
                        "pip install 'clichefix[classifier]' and a model)")
    c.add_argument("--classifier-model", metavar="DIR", help="classifier model folder or cached name (implies --classifier)")
    c.add_argument("--fix", action="store_true",
                   help="apply the safe automatic fixes (invisible characters, no-break spaces, utm_* in URLs) "
                        "to the file in place; from stdin it prints the fixed text and nothing else")
    c.add_argument("--diff", action="store_true",
                   help="show what --fix would change as a diff; writes nothing")
    c.add_argument("--anti-prompt", action="store_true",
                   help="also print an instruction for an LLM that bans the clichés found in the text")
    c.add_argument("--html", type=Path, metavar="FILE",
                   help="write a self-contained HTML report: the text with every flagged place highlighted")
    c.add_argument("--dictionary", type=Path, help="folder with extra marker YAML files")
    c.add_argument("--config", type=Path, metavar="FILE",
                   help="config file (default: nearest .clichefix.toml or [tool.clichefix] in pyproject.toml)")
    c.add_argument("--no-config", action="store_true", help="ignore any config file")
    c.add_argument("--categories", metavar="LIST",
                   help=f"only these categories, comma-separated ({', '.join(CATEGORIES)}, human); "
                        "the score is computed from what is kept")
    c.add_argument("--min-weight", type=float, default=0.0, metavar="W",
                   help="drop hits and signals with an effective weight below W (e.g. 2 keeps only the strong ones); "
                        "the score is computed from what is kept")
    d = sub.add_parser("diff", help="compare two versions of a text: what clichés left, what appeared, how the score moved")
    d.add_argument("old", help="the earlier version")
    d.add_argument("new", help="the later version")
    d.add_argument("--json", action="store_true", help="machine-readable output")
    d.add_argument("--mode", default=None, choices=[*load_modes(), "auto"], help="text type (default: config file, else general)")
    d.add_argument("--era", metavar="ERA|DATE", help="model era of the texts")
    d.add_argument("--no-detectors", action="store_true", help="dictionary markers only")
    d.add_argument("--dictionary", type=Path, help="folder with extra marker YAML files")
    d.add_argument("--config", type=Path, metavar="FILE", help="config file")
    d.add_argument("--no-config", action="store_true", help="ignore any config file")
    return p


def _summary(done) -> str:
    if not done.changed:
        return "nothing to fix"
    return "fixed " + ", ".join(f"{rule} x{n}" for rule, n in done.changes.items())


def _config_for(args) -> Config:
    if args.no_config:
        return Config()
    paths = getattr(args, "paths", None)
    target = (paths[0] if paths else None) or getattr(args, "new", None)
    start = (Path(target).resolve() if Path(target).is_dir() else Path(target).resolve().parent) if target else None
    path = args.config or find_config(start)
    return load_config(path) if path else Config()


def _opts(args, cfg: Config, filename: str | None) -> dict:
    """analyze() keyword arguments: the config file first, command-line flags on top."""
    opts = cfg.options()
    if filename:
        opts["filename"] = filename  # a hint for --mode auto
    if args.mode:
        opts["mode"] = args.mode
    if args.era:
        opts["era"] = args.era
    if getattr(args, "grammar_model", None):
        opts["grammar"] = args.grammar_model
    elif getattr(args, "grammar", False):
        opts["grammar"] = True
    if getattr(args, "classifier_model", None):
        opts["classifier"] = args.classifier_model
    elif getattr(args, "classifier", False):
        opts["classifier"] = True
    if getattr(args, "categories", None):
        opts["categories"] = [c.strip() for c in args.categories.split(",") if c.strip()]
    if getattr(args, "min_weight", 0):
        opts["min_weight"] = args.min_weight
    if args.dictionary:
        opts["dictionary_dir"] = args.dictionary
    if args.no_detectors:
        opts["detectors"] = False
    return opts


TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".rst", ".adoc", ".text"}


def _files_in(folder: Path) -> list[Path]:
    skip = {".git", "node_modules", ".venv", "venv", "__pycache__"}
    return sorted(p for p in folder.rglob("*")
                  if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES and not skip & set(p.parts))


def _expand(paths: list[str]) -> tuple[list[Path], Path | None]:
    """Files to check: folders expand to their text files, named files are taken as given.
    The second value is the folder to show names relative to (only when a single folder was given)."""
    files: list[Path] = []
    for raw in paths:
        p = Path(raw)
        files += _files_in(p) if p.is_dir() else [p]
    base = Path(paths[0]) if len(paths) == 1 and Path(paths[0]).is_dir() else None
    return files, base


def _check_many(args, cfg: Config, files: list[Path], base: Path | None) -> int:
    if not files:
        print(f"clichefix: no text files ({', '.join(sorted(TEXT_SUFFIXES))}) in {', '.join(args.paths)}", file=sys.stderr)
        return 2
    results = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
            report = analyze(text, **_opts(args, cfg, str(path)))
        except UnicodeDecodeError:
            print(f"clichefix: skipped {path} (not UTF-8)", file=sys.stderr)
            continue
        except OSError as exc:
            print(f"clichefix: cannot read {path}: {exc}", file=sys.stderr)
            return 2
        except ValueError as exc:  # bad --era or --categories
            print(f"clichefix: {exc}", file=sys.stderr)
            return 2
        results.append((path, report))
    fail_above = args.fail_above if args.fail_above is not None else cfg.fail_above
    if args.json:
        print(json.dumps({**envelope(), "files": [{"file": str(p), **asdict(r)} for p, r in results]},
                         ensure_ascii=False, indent=2))
    else:
        from rich.console import Console
        from rich.table import Table

        table = Table(title=f"{base or 'files'}: {len(results)} files, worst first")
        for col, right in (("file", False), ("score", True), ("label", False), ("words", True), ("hits", True)):
            table.add_column(col, justify="right" if right else "left")
        for p, r in sorted(results, key=lambda x: -x[1].score):
            table.add_row(str(p.relative_to(base)) if base else str(p), str(r.score), r.label, str(r.words), str(len(r.matches)))
        Console().print(table)
        short = sum(r.words < SHORT_TEXT_WORDS for _, r in results)
        if short:
            print(f"{short} file(s) are under {SHORT_TEXT_WORDS} words: their score is less reliable.")
        print(NOTE)
    worst = max((r.score for _, r in results), default=0)
    return 1 if fail_above is not None and worst > fail_above else 0


def _diff(args) -> int:
    try:
        cfg = _config_for(args)
        old_text = Path(args.old).read_text(encoding="utf-8")
        new_text = Path(args.new).read_text(encoding="utf-8")
        old = analyze(old_text, **_opts(args, cfg, args.old))
        new = analyze(new_text, **_opts(args, cfg, args.new))
    except (ConfigError, OSError, ValueError) as exc:
        print(f"clichefix: {exc}", file=sys.stderr)
        return 2
    from collections import Counter

    def tally(r):
        # words and phrases by their text; formatting and structure by marker id (their text is a fragment)
        return Counter(m.text.strip().lower() if m.category in ("lexical", "phrasal", "tonal", "fiction")
                       and len(m.text) <= 40 else m.marker_id for m in r.matches)

    a, b = tally(old), tally(new)
    gone, added = a - b, b - a
    sig_old = {s.id for s in old.signals if s.weight > 0}
    sig_new = {s.id for s in new.signals if s.weight > 0}
    if args.json:
        print(json.dumps({**envelope(), "score_old": old.score, "score_new": new.score, "hits_old": len(old.matches),
                          "hits_new": len(new.matches), "removed": dict(gone), "added": dict(added),
                          "signals_removed": sorted(sig_old - sig_new), "signals_added": sorted(sig_new - sig_old)},
                         ensure_ascii=False, indent=2))
        return 0
    print(f"Score: {old.score} -> {new.score} ({new.score - old.score:+d}), "
          f"hits {len(old.matches)} -> {len(new.matches)}, words {old.words} -> {new.words}")
    for title, items in (("Gone", gone), ("New", added)):
        if items:
            print(f"{title}: " + ", ".join(f"'{k}'" + (f" x{n}" if n > 1 else "") for k, n in items.items()))
    for title, ids in (("Whole-text signals gone", sig_old - sig_new), ("Whole-text signals new", sig_new - sig_old)):
        if ids:
            print(f"{title}: {', '.join(sorted(ids))}")
    if not (gone or added or sig_old ^ sig_new):
        print("No change in flagged places.")
    print(NOTE)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "diff":
        return _diff(args)
    try:
        cfg = _config_for(args)
    except (ConfigError, OSError) as exc:
        print(f"clichefix: {exc}", file=sys.stderr)
        return 2
    args.file = args.paths[0] if len(args.paths) == 1 else None
    if len(args.paths) > 1 or (args.file and Path(args.file).is_dir()):
        if args.fix or args.diff or args.html:
            print("clichefix: --fix, --diff and --html work on one file, not a folder or several files", file=sys.stderr)
            return 2
        files, base = _expand(args.paths)
        return _check_many(args, cfg, files, base)
    if not args.file and sys.stdin.isatty():
        print("clichefix: no input. Give a file or folder (clichefix check FILE) or pipe text in "
              "(cat draft.txt | clichefix check).", file=sys.stderr)
        return 2
    try:
        text = Path(args.file).read_text(encoding="utf-8") if args.file else sys.stdin.read()
    except (OSError, UnicodeDecodeError) as exc:
        print(f"clichefix: cannot read {args.file}: {exc}", file=sys.stderr)
        return 2
    if not text.strip():
        print(f"clichefix: {args.file or 'stdin'} is empty, nothing to check.", file=sys.stderr)
        return 2
    if args.fix or args.diff:
        done = fixer.fix(text)
        if args.diff:
            diff = difflib.unified_diff(text.splitlines(keepends=True), done.text.splitlines(keepends=True),
                                        args.file or "stdin", (args.file or "stdin") + " (fixed)")
            sys.stdout.writelines(diff)
            print(f"clichefix: {_summary(done)}", file=sys.stderr)
            return 0
        if not args.file:
            sys.stdout.write(done.text)
            print(f"clichefix: {_summary(done)}", file=sys.stderr)
            return 0
        if done.changed:
            Path(args.file).write_text(done.text, encoding="utf-8")
        print(f"clichefix: {_summary(done)}", file=sys.stderr)
        text = done.text
    opts = _opts(args, cfg, args.file)
    try:
        report = analyze(text, **opts)
    except (ValueError, GrammarUnavailable, ClassifierUnavailable) as exc:  # bad --era, missing spaCy or model
        print(f"clichefix: {exc}", file=sys.stderr)
        return 2
    if args.html:
        args.html.write_text(render_html(text, report, f"clichefix: {args.file or 'stdin'}"), encoding="utf-8")
        print(f"clichefix: wrote {args.html}", file=sys.stderr)
    fail_above = args.fail_above if args.fail_above is not None else cfg.fail_above
    if args.json:
        extra = {"anti_prompt": antiprompt.build(report)} if args.anti_prompt else {}
        print(json.dumps(to_dict(report, **extra), ensure_ascii=False, indent=2))
    else:
        if report.mode_detected:
            print(f"mode: {report.mode} (detected)")
        render_terminal(text, report)
        if args.anti_prompt:
            block = antiprompt.build(report)
            print("\nAnti-prompt:\n" + (block or "(nothing found to ban)"))
    if fail_above is not None and report.score > fail_above:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
