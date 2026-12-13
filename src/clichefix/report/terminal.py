"""Colored terminal output with a per-category table."""

from __future__ import annotations

from collections.abc import Sequence

from ..logistic import logistic_line
from ..models import Report
from ..verdict import verdict_for_report

try:  # rich is optional: `pip install clichefix[rich]` for colours; without it the output is plain text
    from rich.console import Console
    from rich.table import Table
    from rich.text import Text
except ImportError:  # pragma: no cover - depends on the environment
    Console = Table = Text = None  # type: ignore[assignment,misc]

NOTE = "Editing aid, not an AI detector: the score shows how templated the text sounds."


def have_rich() -> bool:
    return Console is not None


def print_table(title: str, columns: Sequence[tuple[str, bool]], rows: Sequence[Sequence[str]]) -> None:
    """Print a table; `columns` are (name, right-aligned). Plain aligned text when rich is missing."""
    if have_rich():
        table = Table(title=title)
        for name, right in columns:
            table.add_column(name, justify="right" if right else "left")
        for row in rows:
            table.add_row(*row)
        Console().print(table)
        return
    widths = [max(len(name), *(len(r[i]) for r in rows)) if rows else len(name) for i, (name, _) in enumerate(columns)]

    def line(cells: Sequence[str]) -> str:
        return "  ".join(c.rjust(w) if right else c.ljust(w)
                         for c, w, (_, right) in zip(cells, widths, columns, strict=True)).rstrip()
    print(f"\n{title}")
    print(line([name for name, _ in columns]))
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print(line(row))


def score_line(report: Report) -> str:
    """The hand score, plus the logistic sentence only when the caller asked for it."""
    hand = (f"Score: {report.score}/100 (hand, {report.label}), {report.words} words, "
            f"{len(report.matches)} hits (dictionary {report.dictionary_version})")
    if report.score_name != "logistic" or report.logistic_score is None or report.logistic_cut is None:
        return hand
    return hand + "\n" + logistic_line(report.logistic_score, report.logistic_cut)


def render_terminal(text: str, report: Report) -> None:
    if not have_rich():
        _render_plain(text, report)
        return
    _render_rich(text, report)


def _shares(report: Report, items) -> list[tuple[str, str, str]]:
    pushing_up = sum(v for v in report.category_scores.values() if v > 0)
    return [(name, f"{dens:.2f}", f"{100 * dens / pushing_up:.0f}%" if dens > 0 and pushing_up else "counts in favour")
            for name, dens in items]


def _render_plain(text: str, report: Report) -> None:
    print(text)
    print_table("By category (weighted hits per 1000 words)",
                [("category", False), ("density", True), ("share of score", True)],
                _shares(report, sorted(report.category_scores.items(), key=lambda kv: -kv[1])))
    if report.contributions:
        print_table("Biggest contributors (marker or whole-text signal)",
                    [("id", False), ("density", True), ("share of score", True)],
                    _shares(report, list(report.contributions.items())[:8]))
    print()
    for m in report.matches:
        hint = f"  ->  {m.suggestion}" if m.suggestion else ""
        print(f"{m.text} ({m.category}): {m.explanation_en}{hint}")
    for sig in report.signals:
        sign = "-" if sig.weight < 0 else "+"
        print(f"{sign} {sig.id} ({sig.category}, value {sig.value}, threshold {sig.threshold}): {sig.explanation_en}")
    print(f"\n{score_line(report)}")
    for warning in report.warnings:
        print(f"Warning: {warning}")
    if report.ai_likelihood is not None:
        print(f"Classifier: {report.ai_likelihood:.2f} estimated probability of AI text "
              f"({report.classifier_model}); separate from the score, a black box, not proof")
    if report.predictability is not None:
        print(f"Predictability: {report.predictability:.2f} (Binoculars; lower = more predictable, more model-like)")
        print("It is not part of the score and not proof of authorship.")
        print(f"Models: {report.predictability_models}")
    verdict = verdict_for_report(report)
    if verdict:
        print(verdict)
    print(NOTE)


def _render_rich(text: str, report: Report) -> None:
    console = Console()
    out = Text(text)
    for m in report.matches:
        out.stylize("bold black on yellow", m.start, m.end)
    console.print(out)
    console.print()
    pushing_up = sum(v for v in report.category_scores.values() if v > 0)
    table = Table(title="By category (weighted hits per 1000 words)")
    table.add_column("category")
    table.add_column("density", justify="right")
    table.add_column("share of score", justify="right")
    for cat, dens in sorted(report.category_scores.items(), key=lambda kv: -kv[1]):
        share = f"{100 * dens / pushing_up:.0f}%" if dens > 0 and pushing_up else "counts in favour"
        table.add_row(cat, f"{dens:.2f}", share)
    console.print(table)
    if report.contributions:
        top = Table(title="Biggest contributors (marker or whole-text signal)")
        top.add_column("id")
        top.add_column("density", justify="right")
        top.add_column("share of score", justify="right")
        for src, dens in list(report.contributions.items())[:8]:
            share = f"{100 * dens / pushing_up:.0f}%" if dens > 0 and pushing_up else "counts in favour"
            top.add_row(src, f"{dens:.2f}", share)
        console.print(top)
    for m in report.matches:
        hint = f"  ->  {m.suggestion}" if m.suggestion else ""
        console.print(f"[yellow]{m.text}[/yellow] ({m.category}): {m.explanation_en}{hint}")
    for sig in report.signals:
        sign = "[green]-[/green]" if sig.weight < 0 else "[magenta]+[/magenta]"
        console.print(f"{sign} [bold]{sig.id}[/bold] ({sig.category}, value {sig.value}, "
                      f"threshold {sig.threshold}): "
                      f"{sig.explanation_en}")
    console.print(f"\n{score_line(report)}")
    for warning in report.warnings:
        console.print(f"[yellow]Warning: {warning}[/yellow]")
    if report.ai_likelihood is not None:
        console.print(f"Classifier: [bold]{report.ai_likelihood:.2f}[/bold] estimated probability of AI text "
                      f"({report.classifier_model}); separate from the score, a black box, not proof")
    if report.predictability is not None:
        console.print(f"Predictability: [bold]{report.predictability:.2f}[/bold] (Binoculars; lower = more predictable, "
                      "more model-like)")
        console.print("It is not part of the score and not proof of authorship.")
        console.print(f"Models: {report.predictability_models}", markup=False)
    verdict = verdict_for_report(report)
    if verdict:
        console.print(verdict, markup=False)
    console.print(f"[dim]{NOTE}[/dim]")
