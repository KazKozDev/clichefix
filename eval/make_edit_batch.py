"""Pick 15 `plain` model texts for a person to edit by hand (variant `edited`, plan 2.1.2).

    python eval/make_edit_batch.py [--out eval/edit_me] [--seed 11]

Three tasks per genre, models rotating, so every genre and model appears. The picks are random: they are not chosen
by score, so the result says how a typical text fares after editing. Open each file in `edit_me/`, rewrite about a
third of it the way you would polish your own draft (change what you would change, leave the rest), and save it
under the same name. Move the finished files with `mv eval/edit_me/*.txt eval/corpus/llm/` (only the ones you really edited)
and run `python eval/build_meta.py`.
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

from evallib import CORPUS, load_prompts

MODELS = ["claude", "gpt", "grok", "gemini", "deepseek"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "edit_me")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--per-genre", type=int, default=3)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    prompts = load_prompts()
    args.out.mkdir(parents=True, exist_ok=True)
    lines = ["# Files to edit", "", "| file to create in corpus/llm/ | the task the model was given |", "|---|---|"]
    n = 0
    for genre in sorted({p["genre"] for p in prompts}):
        pool = [p for p in prompts if p["genre"] == genre]
        for p in rng.sample(pool, args.per_genre):
            model = MODELS[n % len(MODELS)]
            n += 1
            src = CORPUS / "llm" / f"{model}__{p['id']}__plain.txt"
            if not src.exists():
                alt = next((m for m in MODELS if (CORPUS / "llm" / f"{m}__{p['id']}__plain.txt").exists()), None)
                if alt is None:
                    continue
                model, src = alt, CORPUS / "llm" / f"{alt}__{p['id']}__plain.txt"
            (args.out / src.name.replace("__plain", "__edited")).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
            lines.append(f"| `{model}__{p['id']}__edited.txt` | {p['task']} |")
    (args.out / "README.md").write_text("\n".join(lines) + "\n\n" + (__doc__ or "").split("\n\n", 1)[1], encoding="utf-8")
    print(f"{n} files in {args.out}")


if __name__ == "__main__":
    main()
