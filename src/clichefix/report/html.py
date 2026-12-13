"""Self-contained HTML report: the text with every flagged place highlighted, a tooltip on each one."""

from __future__ import annotations

from html import escape

from ..logistic import logistic_line
from ..models import Match, Report
from ..verdict import verdict_for_report

COLORS = {"lexical": "#ffe28a", "phrasal": "#ffc9a3", "structural": "#c9e4ff", "format": "#e2d4ff",
          "tonal": "#ffd1e3", "fiction": "#cdeccd"}


def _groups(matches: list[Match]) -> list[list[Match]]:
    """Matches sorted by position; overlapping ones are merged into one group so each character is marked once."""
    groups: list[list[Match]] = []
    end = -1
    for m in sorted(matches, key=lambda x: (x.start, -x.end)):
        if m.end <= m.start:
            continue
        if groups and m.start < end:
            groups[-1].append(m)
            end = max(end, m.end)
        else:
            groups.append([m])
            end = m.end
    return groups


def _tip(group: list[Match]) -> str:
    lines = []
    for m in group:
        tip = f"{m.text.strip()} ({m.category}, weight {m.weight:g}): {m.explanation_en}"
        if m.suggestion:
            tip += f" -> {m.suggestion}"
        lines.append(tip)
    return "\n".join(lines)


def render_html(text: str, report: Report, title: str = "clichefix report") -> str:
    parts: list[str] = []
    pos = 0
    for n, g in enumerate(_groups(report.matches), 1):
        start, end = min(m.start for m in g), max(m.end for m in g)
        parts.append(escape(text[pos:start]))
        top = max(g, key=lambda m: m.weight)
        parts.append(f'<mark id="h{n}" style="background:{COLORS.get(top.category, "#ffe28a")}" '
                     f'title="{escape(_tip(g), quote=True)}">{escape(text[start:end])}<sup>{n}</sup></mark>')
        pos = end
    parts.append(escape(text[pos:]))

    findings = "".join(
        f'<li><b>{escape(s.id)}</b> ({s.category}, {"counts against the score" if s.weight > 0 else "counts in favour"}): '
        f"{escape(s.explanation_en)} <i>measured {s.value}, threshold {s.threshold}</i></li>" for s in report.signals)
    rows = "".join(
        f'<li><a href="#h{n}"><mark style="background:{COLORS.get(max(g, key=lambda m: m.weight).category, "#ffe28a")}">'
        f"{escape(' / '.join(dict.fromkeys(m.text.strip() for m in g)))}</mark></a> "
        f"{escape(' | '.join(m.explanation_en for m in g))}"
        + "".join(f" <i>&rarr; {escape(m.suggestion)}</i>" for m in g if m.suggestion) + "</li>"
        for n, g in enumerate(_groups(report.matches), 1))
    legend = "".join(f'<span style="background:{c}">{k}</span> ' for k, c in COLORS.items())
    classifier = (f"<p>Classifier: {report.ai_likelihood:.2f} estimated probability of AI text "
                  f"({escape(str(report.classifier_model))}); separate from the score, a black box.</p>"
                  if report.ai_likelihood is not None else "")
    predictability = (f"<p>Predictability: {report.predictability:.2f} (Binoculars; lower = more predictable, more "
                      f"model-like; {escape(str(report.predictability_models))}). Not part of the score, not proof.</p>"
                      if report.predictability is not None else "")
    warnings = "".join(f'<p class="note"><b>Warning:</b> {escape(w)}</p>' for w in report.warnings)
    alt = ""
    if report.logistic_score is not None and report.logistic_cut is not None:
        alt = f"<p>{escape(logistic_line(report.logistic_score, report.logistic_cut))}</p>"
    found = verdict_for_report(report)
    verdict = f"<p>{escape(found)}</p>" if found else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{escape(title)}</title>
<style>
body{{font:16px/1.6 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#222}}
.text{{white-space:pre-wrap;border:1px solid #ddd;border-radius:6px;padding:1rem;background:#fafafa}}
mark{{padding:0 2px;border-radius:3px;cursor:help}} sup{{font-size:.65em;color:#666;margin-left:1px}}
.score{{font-size:1.4rem}} .legend span{{padding:1px 6px;border-radius:3px;font-size:.85rem}}
li{{margin:.3rem 0}} .note{{color:#666;font-size:.9rem}}
</style></head><body>
<h1>{escape(title)}</h1>
<p class="score">Score <b>{report.score}/100</b> (hand) ({report.label}) &middot; {report.words} words &middot;
{len(report.matches)} flagged places &middot; mode {escape(report.mode)} &middot; dictionary {escape(report.dictionary_version)}</p>
{alt}{warnings}<p class="legend">{legend}</p>
{classifier}{predictability}{verdict}<h2>Text</h2>
<div class="text">{"".join(parts)}</div>
<h2>Whole-text findings (no single place to point at)</h2>
<ul>{findings or "<li>none</li>"}</ul>
<h2>Every flagged place</h2>
<ol style="list-style:none;padding:0">{rows or "<li>none</li>"}</ol>
<p class="note">Editing aid, not an AI detector: it shows where the text sounds like typical LLM output and cannot
tell who wrote it. Hover a highlight for the reason and a suggested replacement.</p>
</body></html>
"""
