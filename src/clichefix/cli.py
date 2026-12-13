"""Command line: clichefix check FILE [--json] [--fail-above N]."""

from __future__ import annotations

import argparse
import difflib
import json
import os
import subprocess
import sys
from dataclasses import asdict, replace
from pathlib import Path
from urllib.parse import urlparse

from . import antiprompt, baseline, comments, commitmsg, fixer, gitscope, initcmd
from . import rewrite as rewrite_mod
from .api import analyze
from .config import Config, ConfigError, find_config, load_config
from .detectors.classifier import ClassifierUnavailable
from .detectors.grammar import GrammarUnavailable
from .detectors.predictability import PredictabilityUnavailable
from .models import CATEGORIES
from .modes import load_modes
from .report.formats import github_annotations, sarif
from .report.html import render_html
from .report.jsonout import envelope, to_dict
from .report.terminal import print_table, render_terminal
from .scoring import SHORT_TEXT_WORDS

NOTE = ("clichefix shows where text sounds like typical LLM output. "
        "It cannot tell who wrote it.")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="clichefix", description=NOTE)
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check", help="analyze a file or stdin")
    c.add_argument("paths", nargs="*", metavar="PATH",
                   help="a text file, a folder, or several of them (table, worst first); omit to read stdin")
    c.add_argument("--json", action="store_true", help="machine-readable output (same as --format json)")
    c.add_argument("--format", choices=("text", "json", "github", "sarif"), default=None,
                   help="output: text (default), json, github (workflow annotations for Actions), "
                        "sarif (code scanning)")
    c.add_argument("--diff-base", metavar="REV",
                   help="only count hits on lines changed since this git revision (for pull requests); "
                        "whole-text signals are switched off")
    c.add_argument("--baseline", nargs="?", const=baseline.DEFAULT_FILE, metavar="FILE",
                   help=f"ignore findings already listed in this baseline file, so only new ones count "
                        f"(default file {baseline.DEFAULT_FILE}); create or refresh it with --update-baseline")
    c.add_argument("--update-baseline", action="store_true",
                   help="write the current findings to the baseline file (see --baseline) and exit 0")
    c.add_argument("--commit-msg", action="store_true",
                   help="the input is a git commit message (a file such as .git/COMMIT_EDITMSG, or stdin): comment "
                        "lines, trailers (Co-Authored-By, Fixes #1) and merge/fixup messages are ignored, and only "
                        f"texts under {commitmsg.MIN_WORDS} words get the 'too short' warning")
    c.add_argument("--comments", action="store_true",
                   help="check the comments and docstrings of source files (.py .js .ts .go .rs .java .c .sh ...) as "
                        f"prose; code is ignored; folders then scan these files; dictionary markers only, mode docs "
                        f"unless --mode is given, 'too short' warning under {comments.MIN_WORDS} words")
    c.add_argument("--fail-above", type=int, metavar="N", help="exit 1 if the hand score is above N (for CI)")
    c.add_argument("--score", choices=("hand", "logistic"), default=None,
                   help="hand is the 0-100 score (default); logistic prints the frozen batch-1 score "
                        "(weights and cut from data/logistic.json) and leaves the hand score in place")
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
    c.add_argument("--predictability", action="store_true",
                   help="also report a Binoculars predictability number from two local language models (slow, about "
                        "10 GB of memory; does not change the score; needs clichefix[classifier])")
    c.add_argument("--predictability-models", nargs=2, metavar=("OBSERVER", "PERFORMER"),
                   help="the two models for --predictability: folders or cached names with one tokenizer (implies it)")
    c.add_argument("--fix-words", action="store_true",
                   help="also swap a short list of stock words for the plain word (leverage -> use; exact form only, "
                        "see docs); with --fix, --diff or alone; stdin prints the result")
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
    d.add_argument("--format", choices=("text", "json", "github"), default=None,
                   help="output: text (default), json, or github (annotations when a finding's "
                        "count goes up; a move, or the same finding removed in one place and "
                        "added in another, is not annotated)")
    d.add_argument("--mode", default=None, choices=[*load_modes(), "auto"], help="text type (default: config file, else general)")
    d.add_argument("--era", metavar="ERA|DATE", help="model era of the texts")
    d.add_argument("--no-detectors", action="store_true", help="dictionary markers only")
    d.add_argument("--dictionary", type=Path, help="folder with extra marker YAML files")
    d.add_argument("--config", type=Path, metavar="FILE", help="config file")
    d.add_argument("--no-config", action="store_true", help="ignore any config file")
    i = sub.add_parser("init", help="write a starter .clichefix.toml and a steering block for coding agents")
    i.add_argument("folder", nargs="?", default=".", help="project folder (default: here)")
    i.add_argument("--force", action="store_true", help="overwrite an existing .clichefix.toml")
    i.add_argument("--agents-file", default="AGENTS.md", metavar="NAME",
                   help="file that gets the agent block (default AGENTS.md; CLAUDE.md for Claude Code)")
    i.add_argument("--no-agents", action="store_true", help="write only the config file")
    i.add_argument("--cursor", action="store_true", help="also write the Cursor rule .cursor/rules/clichefix.mdc")
    i.add_argument("--remove-agents", action="store_true", help="remove the agent block and do nothing else")
    v = sub.add_parser("export-vale", help="write the dictionary as a Vale style (one rule per marker)")
    v.add_argument("folder", help="Vale StylesPath: the style folder is created inside it")
    v.add_argument("--name", default="Clichefix", help="style name (default Clichefix)")
    v.add_argument("--min-weight", type=int, default=1, help="leave out markers lighter than this (1-5)")
    wp = sub.add_parser("export-web", help="write one self-contained HTML page that checks text in the browser (nothing is uploaded)")
    wp.add_argument("out", type=Path, nargs="?", default=Path("clichefix.html"), help="output file (default clichefix.html)")
    sub.add_parser("mcp", help="run as an MCP server over stdio, so coding agents can call check/explain/anti_prompt/fix")
    w = sub.add_parser("rewrite", help="ask an LLM (your own ANTHROPIC_API_KEY, or a local model with --base-url) to rewrite "
                                       "the draft, check it again and retry; prints the result")
    w.add_argument("file", help="text file to rewrite (never modified)")
    w.add_argument("--model", default=None, help="model id (default: CLICHEFIX_REWRITE_MODEL, or claude-sonnet-5-5 for Anthropic)")
    w.add_argument("--base-url", default=None, help="a local or OpenAI-compatible server instead of Anthropic, "
                   "e.g. http://localhost:11434/v1 for Ollama (also CLICHEFIX_REWRITE_URL); then --model is required")
    w.add_argument("--rounds", type=int, default=3, help="at most this many tries; later ones fix only what is still flagged (default 3)")
    w.add_argument("--diff", action="store_true", help="print what changed (unified diff) instead of the whole text")
    w.add_argument("--out", type=Path, default=None, help="write the rewritten text here instead of stdout")
    w.add_argument("--mode", default="general", help="mode used for the check that guides the rewrite")
    w.add_argument("--no-config", action="store_true", help=argparse.SUPPRESS)
    w.add_argument("--config", type=Path, default=None, help=argparse.SUPPRESS)
    return p


def _rewrite(args) -> int:
    try:
        text = Path(args.file).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"clichefix: cannot read {args.file}: {exc}", file=sys.stderr)
        return 2
    before = analyze(text, mode=args.mode)
    base_url = args.base_url or os.environ.get("CLICHEFIX_REWRITE_URL")
    target = f"{urlparse(base_url).netloc or base_url}" if base_url else "api.anthropic.com with your own API key"
    print(f"clichefix: sending {before.words} words to {target} (score before: {before.score}).", file=sys.stderr)
    try:
        done = rewrite_mod.rewrite(text, before, model=args.model, max_rounds=args.rounds, mode=args.mode,
                                   base_url=base_url)
    except rewrite_mod.RewriteError as exc:
        print(f"clichefix: {exc}", file=sys.stderr)
        return 2
    for w in done.warnings:
        print(f"clichefix: warning: {w}", file=sys.stderr)
    print("clichefix: score " + " -> ".join(str(x) for x in done.scores) + ". Read the result before you use it.",
          file=sys.stderr)
    if not done.ok:
        print("clichefix: the result still has the problems above, so the score does not mean the text is better. "
              "Try another model or a longer --rounds.", file=sys.stderr)
    if args.out:
        args.out.write_text(done.text, encoding="utf-8")
    if args.diff:
        sys.stdout.writelines(difflib.unified_diff(text.splitlines(True), done.text.splitlines(True),
                                                   "original", "rewritten"))
    elif not args.out:
        sys.stdout.write(done.text)
    return 0 if done.ok else 1


def _init(args) -> int:
    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"clichefix: {folder} is not a folder", file=sys.stderr)
        return 2
    if args.remove_agents:
        print(initcmd.remove_agents(folder, args.agents_file))
        return 0
    print(initcmd.write_config(folder, args.force))
    if not args.no_agents:
        print(initcmd.write_agents(folder, args.agents_file))
    if args.cursor:
        print(initcmd.write_cursor_rule(folder))
    return 0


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
    if getattr(args, "predictability_models", None):
        opts["predictability"] = tuple(args.predictability_models)
    elif getattr(args, "predictability", False):
        opts["predictability"] = True
    if getattr(args, "categories", None):
        opts["categories"] = [c.strip() for c in args.categories.split(",") if c.strip()]
    if getattr(args, "min_weight", 0):
        opts["min_weight"] = args.min_weight
    if args.dictionary:
        opts["dictionary_dir"] = args.dictionary
    if getattr(args, "score", None):
        opts["score"] = args.score
    if args.no_detectors:
        opts["detectors"] = False
    if getattr(args, "commit_msg", False):
        opts["short_text_words"] = commitmsg.MIN_WORDS
    if getattr(args, "comments", False):
        opts["short_text_words"] = comments.MIN_WORDS
        opts["detectors"] = False  # the blanked gaps would make whole-text signals meaningless
        if not args.mode:
            opts["mode"] = "docs"
    return opts


def _prepared(args, text: str, path: str | Path | None = None) -> str:
    """The text to analyze, with the same offsets as the file: for --commit-msg git's comments and trailers are blanked,
    for --comments everything but the comments and docstrings of a source file."""
    if getattr(args, "commit_msg", False):
        return commitmsg.mask(text)
    if getattr(args, "comments", False) and path:
        return comments.extract(text, Path(path).suffix)
    return text


TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".rst", ".adoc", ".text"}


def _files_in(folder: Path, suffixes: set[str] = TEXT_SUFFIXES) -> list[Path]:
    skip = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", "vendor"}
    return sorted(p for p in folder.rglob("*")
                  if p.is_file() and p.suffix.lower() in suffixes and not skip & set(p.relative_to(folder).parts))


def _expand(paths: list[str], suffixes: set[str] = TEXT_SUFFIXES) -> tuple[list[Path], Path | None]:
    """Files to check: folders expand to their text files, named files are taken as given.
    The second value is the folder to show names relative to (only when a single folder was given)."""
    files: list[Path] = []
    for raw in paths:
        p = Path(raw)
        files += _files_in(p, suffixes) if p.is_dir() else [p]
    base = Path(paths[0]) if len(paths) == 1 and Path(paths[0]).is_dir() else None
    return files, base


def _format(args) -> str:
    return "json" if args.json else (args.format or "text")


SCOPE_ERRORS = (gitscope.GitScopeError, baseline.BaselineError)


def _scoped(args, path: Path | None, text: str, report):
    """Narrow a report to what counts: findings not in the baseline, then lines changed since --diff-base."""
    if args.baseline and not args.update_baseline:
        if getattr(args, "_baseline_data", None) is None:
            args._baseline_data = baseline.load(Path(args.baseline))
        report = baseline.only_new(report, text, args._baseline_data, baseline.file_key(path))
    if args.diff_base and path is not None:
        report = gitscope.restrict(report, text, gitscope.added_lines(args.diff_base, path))
    return report


def _write_baseline(args, items) -> int:
    from . import __version__
    from .dictionary import dictionary_version

    target = Path(args.baseline or baseline.DEFAULT_FILE)
    data = baseline.build(items, __version__, dictionary_version())
    baseline.save(target, data)
    n = sum(sum(v.values()) for v in data["files"].values())
    print(f"clichefix: wrote {target}: {n} known finding(s) in {len(data['files'])} file(s). "
          f"Check with --baseline {target}; only new findings will count.", file=sys.stderr)
    return 0


def _check_many(args, cfg: Config, files: list[Path], base: Path | None) -> int:
    if not files:
        print(f"clichefix: no text files ({', '.join(sorted(TEXT_SUFFIXES))}) in {', '.join(args.paths)}", file=sys.stderr)
        return 2
    results = []
    updates: list = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
            report = analyze(_prepared(args, text, path), **_opts(args, cfg, str(path)))
        except UnicodeDecodeError:
            print(f"clichefix: skipped {path} (not UTF-8)", file=sys.stderr)
            continue
        except OSError as exc:
            print(f"clichefix: cannot read {path}: {exc}", file=sys.stderr)
            return 2
        except ValueError as exc:  # bad --era or --categories
            print(f"clichefix: {exc}", file=sys.stderr)
            return 2
        if args.update_baseline:
            updates.append((baseline.file_key(path), text, report))
            continue
        try:
            report = _scoped(args, path, text, report)
        except SCOPE_ERRORS as exc:
            print(f"clichefix: {exc}", file=sys.stderr)
            return 2
        results.append((path, report, text))
    if args.update_baseline:
        return _write_baseline(args, updates)
    fail_above = args.fail_above if args.fail_above is not None else cfg.fail_above
    fmt = _format(args)
    if fmt == "json":
        print(json.dumps({**envelope(), "files": [{"file": str(p), **asdict(r)} for p, r, _ in results]},
                         ensure_ascii=False, indent=2))
    elif fmt == "github":
        for p, r, t in results:
            _emit_github(p, t, r)
    elif fmt == "sarif":
        print(json.dumps(sarif([(str(p), t, r) for p, r, t in results]), ensure_ascii=False, indent=2))
    else:
        print(f"score: {results[0][1].score_name if results else 'hand'}")
        rows = [(str(p.relative_to(base)) if base else str(p), str(r.score), r.label, str(r.words), str(len(r.matches)))
                for p, r, _ in sorted(results, key=lambda x: -x[1].score)]
        print_table(f"{base or 'files'}: {len(results)} files, worst first",
                    [("file", False), ("score", True), ("label", False), ("words", True), ("hits", True)], rows)
        short = sum(r.words < SHORT_TEXT_WORDS for _, r, _ in results)
        if short:
            print(f"{short} file(s) are under {SHORT_TEXT_WORDS} words: their score is less reliable.")
        print(NOTE)
    worst = max((r.score for _, r, _ in results), default=0)
    return 1 if fail_above is not None and worst > fail_above else 0


def _repo_root(path: Path) -> Path | None:
    """Git toplevel that contains `path`, or None when it is not in a work tree."""
    start = path if path.is_dir() else path.parent
    try:
        proc = subprocess.run(
            ["git", "-C", os.fspath(start), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    top = proc.stdout.strip()
    return Path(top).resolve() if top else None


def _annotation_path(path: str | Path) -> str:
    """Path GitHub can attach an annotation to.

    Inside a git work tree the path is relative to the repository root.
    Otherwise it is relative to the current directory when that stays on the
    same tree, and the path as given when it does not.
    """
    raw = os.fspath(path)
    if raw in ("", "stdin"):
        return raw or "stdin"
    try:
        resolved = Path(raw).expanduser().resolve()
    except OSError:
        return raw
    root = _repo_root(resolved)
    if root is not None:
        try:
            return resolved.relative_to(root).as_posix()
        except ValueError:
            pass
    try:
        return resolved.relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return raw


def _emit_github(path: str | Path, text: str, report) -> None:
    lines = github_annotations(_annotation_path(path), text, report)
    if lines:
        print("\n".join(lines))


def _finding_key(match) -> str:
    # words and phrases by their text; formatting and structure by marker id (their text is a fragment)
    if match.category in ("lexical", "phrasal", "tonal", "fiction") and len(match.text) <= 40:
        return match.text.strip().lower()
    return match.marker_id


def _line_index(text: str, offset: int) -> int:
    return text.count("\n", 0, offset)


def _pair_nearest(old_text: str, new_text: str, old_left: list, new_left: list) -> set[int]:
    """Pair leftover hits of the same key to the nearest line. Returns ids of paired new hits."""
    by_old: dict[str, list] = {}
    by_new: dict[str, list] = {}
    for match in old_left:
        by_old.setdefault(_finding_key(match), []).append(match)
    for match in new_left:
        by_new.setdefault(_finding_key(match), []).append(match)
    paired: set[int] = set()
    for key, olds in by_old.items():
        news = by_new.get(key, [])
        candidates = []
        for oi, old_match in enumerate(olds):
            old_line = _line_index(old_text, old_match.start)
            for ni, new_match in enumerate(news):
                candidates.append((abs(old_line - _line_index(new_text, new_match.start)), ni, oi))
        candidates.sort()
        used_o: set[int] = set()
        used_n: set[int] = set()
        for _dist, ni, oi in candidates:
            if oi in used_o or ni in used_n:
                continue
            used_o.add(oi)
            used_n.add(ni)
            paired.add(id(news[ni]))
    return paired


def _added_matches(old_text: str, new_text: str, old, new) -> list:
    """New-file matches whose finding count went up.

    Hits on unchanged lines are paired with themselves. Leftover hits of the
    same key are a move, or the same finding removed in one place and added in
    another, and are not returned. Only the extras are.
    """
    equal: dict[int, int] = {}
    matcher = difflib.SequenceMatcher(a=old_text.splitlines(), b=new_text.splitlines(), autojunk=False)
    for tag, i1, i2, j1, _j2 in matcher.get_opcodes():
        if tag != "equal":
            continue
        for offset in range(i2 - i1):
            equal[j1 + offset] = i1 + offset
    old_at: dict[tuple[int, str], list] = {}
    for match in old.matches:
        old_at.setdefault((_line_index(old_text, match.start), _finding_key(match)), []).append(match)
    used_old: set[int] = set()
    paired_new: set[int] = set()
    for match in new.matches:
        old_line = equal.get(_line_index(new_text, match.start))
        if old_line is None:
            continue
        for old_match in old_at.get((old_line, _finding_key(match)), []):
            if id(old_match) not in used_old:
                used_old.add(id(old_match))
                paired_new.add(id(match))
                break
    old_left = [match for match in old.matches if id(match) not in used_old]
    new_left = [match for match in new.matches if id(match) not in paired_new]
    paired_new |= _pair_nearest(old_text, new_text, old_left, new_left)
    return [match for match in new.matches if id(match) not in paired_new]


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

    def tally(report):
        return Counter(_finding_key(match) for match in report.matches)

    a, b = tally(old), tally(new)
    gone, added = a - b, b - a
    sig_old = {s.id for s in old.signals if s.weight > 0}
    sig_new = {s.id for s in new.signals if s.weight > 0}
    fmt = "json" if args.json else (args.format or "text")
    if fmt == "github":
        _emit_github(args.new, new_text, replace(new, matches=_added_matches(old_text, new_text, old, new)))
        return 0
    if fmt == "json":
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
    if args.command == "init":
        return _init(args)
    if args.command == "export-vale":
        from .export_vale import export

        res = export(Path(args.folder), args.name, args.min_weight)
        print(f"wrote {res.written} Vale rules to {res.folder}")
        for mid, why in res.skipped:
            print(f"  left out {mid}: {why}")
        print(f"Use it with:\n  StylesPath = {Path(args.folder)}\n  [*.md]\n  BasedOnStyles = {args.name}")
        return 0
    if args.command == "export-web":
        from .export_web import export as export_web

        n, skipped = export_web(args.out)
        print(f"wrote {args.out}: {n} markers" + (f"; left out {', '.join(skipped)}" if skipped else ""))
        return 0
    if args.command == "mcp":
        from .mcp_server import serve

        return serve()
    if args.command == "rewrite":
        return _rewrite(args)
    try:
        cfg = _config_for(args)
    except (ConfigError, OSError) as exc:
        print(f"clichefix: {exc}", file=sys.stderr)
        return 2
    args.file = args.paths[0] if len(args.paths) == 1 else None
    if args.comments and (args.fix or args.fix_words or args.diff):
        print("clichefix: --comments only reads source files, it never edits them: drop --fix, --fix-words and --diff", file=sys.stderr)
        return 2
    if len(args.paths) > 1 or (args.file and Path(args.file).is_dir()):
        if args.fix or args.diff or args.html or args.fix_words:
            print("clichefix: --fix, --fix-words, --diff and --html work on one file, not a folder or several files", file=sys.stderr)
            return 2
        files, base = _expand(args.paths, comments.CODE_SUFFIXES if args.comments else TEXT_SUFFIXES)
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
    if args.fix or args.diff or args.fix_words:
        done = fixer.fix(text) if (args.fix or args.diff) else fixer.FixResult(text)
        if args.fix_words:
            try:
                swapped = fixer.fix_words(done.text, analyze(done.text, **_opts(args, cfg, args.file)).matches)
            except (ValueError, GrammarUnavailable, ClassifierUnavailable, PredictabilityUnavailable) as exc:
                print(f"clichefix: {exc}", file=sys.stderr)
                return 2
            done = fixer.FixResult(swapped.text, {**done.changes, **swapped.changes})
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
        report = analyze(_prepared(args, text, args.file), **opts)
    except (ValueError, GrammarUnavailable, ClassifierUnavailable, PredictabilityUnavailable) as exc:  # bad --era, missing spaCy or model
        print(f"clichefix: {exc}", file=sys.stderr)
        return 2
    if args.update_baseline:
        return _write_baseline(args, [(baseline.file_key(args.file), text, report)])
    if args.diff_base and not args.file:
        print("clichefix: --diff-base needs a file, not stdin", file=sys.stderr)
        return 2
    if args.diff_base or args.baseline:
        try:
            report = _scoped(args, Path(args.file) if args.file else None, text, report)
        except SCOPE_ERRORS as exc:
            print(f"clichefix: {exc}", file=sys.stderr)
            return 2
    if args.html:
        args.html.write_text(render_html(text, report, f"clichefix: {args.file or 'stdin'}"), encoding="utf-8")
        print(f"clichefix: wrote {args.html}", file=sys.stderr)
    fail_above = args.fail_above if args.fail_above is not None else cfg.fail_above
    fmt = _format(args)
    if fmt == "json":
        extra = {"anti_prompt": antiprompt.build(report)} if args.anti_prompt else {}
        print(json.dumps(to_dict(report, **extra), ensure_ascii=False, indent=2))
    elif fmt == "github":
        _emit_github(args.file or "stdin", text, report)
    elif fmt == "sarif":
        print(json.dumps(sarif([(args.file or "stdin", text, report)]), ensure_ascii=False, indent=2))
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
