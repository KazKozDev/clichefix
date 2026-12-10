"""Write eval/prompts/PROMPT-SHEET.md: every prompt to paste into a model, grouped by phase.

    python eval/make_prompt_sheet.py [--phase A|B|C]

The sheet lists the exact file name to save each answer under. Phase D (edited texts) is manual.
"""

from __future__ import annotations

import argparse

from evallib import PROMPTS, load_prompts, load_variants

PHASES = {
    "A": ("2 models, plain, all tasks", ("gpt", "claude"), ("plain",), False),
    "B": ("other 3 models, plain, all tasks", ("grok", "gemini", "deepseek"), ("plain",), False),
    "C": ("all 5 models, no_cliches and humanize, core tasks",
          ("gpt", "claude", "grok", "gemini", "deepseek"), ("no_cliches", "humanize"), True),
}


def build(phase: str) -> list[tuple[str, str, str, str]]:
    """Rows of (file stem, model, variant id, full prompt text)."""
    _, models, variant_ids, core_only = PHASES[phase]
    variants = {v["id"]: v for v in load_variants()}
    rows = []
    for model in models:
        for task in load_prompts():
            if core_only and not task.get("core"):
                continue
            for vid in variant_ids:
                prompt = task["task"] + variants[vid]["suffix"] + " Write about 400 words."
                rows.append((f"{model}__{task['id']}__{vid}", model, vid, prompt))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--phase", choices=sorted(PHASES), help="one phase only (default: all)")
    args = ap.parse_args()
    intro = ("New chat for every prompt: no history, no system prompt, default settings. "
             "Save each answer as `eval/corpus/llm/<file>.txt`. See ../COLLECTING.md.")
    out = ["# Prompt sheet", "", intro, ""]
    total = 0
    for phase in ([args.phase] if args.phase else sorted(PHASES)):
        rows = build(phase)
        total += len(rows)
        out += [f"## Phase {phase}: {PHASES[phase][0]} ({len(rows)} files)", ""]
        model = None
        for stem, m, _vid, prompt in rows:
            if m != model:
                out += [f"### {m}", ""]
                model = m
            out += [f"- [ ] `{stem}.txt`", f"  > {prompt}"]
        out.append("")
    (PROMPTS / "PROMPT-SHEET.md").write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {PROMPTS / 'PROMPT-SHEET.md'} ({total} prompts)")


if __name__ == "__main__":
    main()
