"""Colored terminal output with a per-category table."""

from __future__ import annotations

from rich.console import Console
from rich.table import Table
from rich.text import Text

from ..models import Report

NOTE = "Editing aid, not an AI detector: the score shows how templated the text sounds."


def render_terminal(text: str, report: Report) -> None:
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
    console.print(f"\nScore: [bold]{report.score}/100[/bold] ({report.label}), "
                  f"{report.words} words, {len(report.matches)} hits [dim](dictionary {report.dictionary_version})[/dim]")
    for warning in report.warnings:
        console.print(f"[yellow]Warning: {warning}[/yellow]")
    if report.ai_likelihood is not None:
        console.print(f"Classifier: [bold]{report.ai_likelihood:.2f}[/bold] estimated probability of AI text "
                      f"({report.classifier_model}); separate from the score, a black box, not proof")
    console.print(f"[dim]{NOTE}[/dim]")
