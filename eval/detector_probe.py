"""Run ready-made AI-text classifiers from Hugging Face on the corpus and report how well they separate it.

python eval/detector_probe.py --fakespot DIR --desklib DIR [--split dev]

Only a measuring tool: nothing here is part of the clichefix score. Model directories must already
exist on disk (nothing is downloaded). Their code is not executed: the tiny Desklib head is re-implemented
from its model card and the Fakespot text cleaning from its utils.py. Default split is dev.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from evallib import ROOT, auc, load_docs, mean


def clean_text(t: str) -> str:
    """Fakespot's recommended preprocessing (from its utils.py): strip Markdown and HTML."""
    t = re.sub(r"```.*?```", "", t, flags=re.DOTALL)
    t = re.sub(r"`[^`]*`", "", t)
    t = re.sub(r"!\[.*?\]\(.*?\)", "", t)
    t = re.sub(r"\[([^\]]+)\]\(.*?\)", r"\1", t)
    t = re.sub(r"(\*\*|__)(.*?)\1", r"\2", t)
    t = re.sub(r"(\*|_)(.*?)\1", r"\2", t)
    t = re.sub(r"#+ ", "", t)
    t = re.sub(r"^>.*$", "", t, flags=re.MULTILINE)
    t = re.sub(r"^(\s*[-*+]|\d+\.)\s+", "", t, flags=re.MULTILINE)
    t = re.sub(r"^\s*[-*_]{3,}\s*$", "", t, flags=re.MULTILINE)
    t = re.sub(r"\|.*?\|", "", t)
    t = re.sub(r"<.*?>", "", t)
    t = unescape(t)
    t = t.replace("\n", " ").replace("\t", " ").replace("\r", " ").replace(" ,", ",")
    return re.sub(" +", " ", t)


def device():
    import torch
    return "mps" if torch.backends.mps.is_available() else "cpu"


def fakespot_scorer(path: str):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(path, local_files_only=True).to(device()).eval()

    def score(text: str) -> float:
        enc = tok(clean_text(text), truncation=True, max_length=512, return_tensors="pt").to(device())
        with torch.no_grad():
            return float(torch.softmax(model(**enc).logits, dim=-1)[0, 1])  # label 1 = AI
    return score


def desklib_scorer(path: str):
    import torch
    from safetensors.torch import load_file
    from torch import nn
    from transformers import AutoConfig, AutoModel, AutoTokenizer

    class Head(nn.Module):  # architecture exactly as on the model card
        def __init__(self, cfg):
            super().__init__()
            self.model = AutoModel.from_config(cfg)
            self.classifier = nn.Linear(cfg.hidden_size, 1)

        def forward(self, input_ids, attention_mask):
            h = self.model(input_ids, attention_mask=attention_mask)[0]
            m = attention_mask.unsqueeze(-1).expand(h.size()).float()
            pooled = (h * m).sum(1) / m.sum(1).clamp(min=1e-9)
            return self.classifier(pooled)

    cfg = AutoConfig.from_pretrained(path, local_files_only=True)
    model = Head(cfg)
    model.load_state_dict(load_file(str(Path(path) / "model.safetensors")))
    model.to(device()).eval()
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True)

    def score(text: str) -> float:
        enc = tok(text, truncation=True, max_length=768, return_tensors="pt").to(device())
        with torch.no_grad():
            return float(torch.sigmoid(model(enc["input_ids"], enc["attention_mask"]))[0, 0])
    return score


def report(name: str, rows: list[dict]) -> None:
    hum = [r for r in rows if r["label"] == "human"]
    llm = [r for r in rows if r["label"] == "llm"]
    h = [r[name] for r in hum]
    m = [r[name] for r in llm]
    print(f"\n=== {name}: AUC {auc(m, h):.3f} | mean p(AI) human {mean(h):.2f}, model {mean(m):.2f}")
    for t in (0.5, 0.9):
        fpr = sum(x >= t for x in h) / len(h)
        tpr = sum(x >= t for x in m) / len(m)
        print(f"  p >= {t}: human flagged {fpr:.0%}, model flagged {tpr:.0%}")
    print("  by genre (AUC):  " + "  ".join(
        f"{g} {auc([r[name] for r in llm if r['genre'] == g], [r[name] for r in hum if r['genre'] == g]):.2f}"
        for g in sorted({r['genre'] for r in rows})))
    print("  by model (mean p(AI), AUC vs all human):")
    for mod in sorted({r["model"] for r in llm}):
        xs = [r[name] for r in llm if r["model"] == mod]
        print(f"    {mod:9s} n={len(xs):3d}  mean {mean(xs):.2f}  AUC {auc(xs, h):.2f}")
    print("  by variant (mean p(AI)): " + "  ".join(
        f"{v} {mean([r[name] for r in llm if r['variant'] == v]):.2f}" for v in sorted({r['variant'] for r in llm})))


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--fakespot", help="model directory")
    ap.add_argument("--desklib", help="model directory")
    ap.add_argument("--split", default="dev", choices=["dev", "holdout", "all"])
    ap.add_argument("--csv", type=Path, default=ROOT / "results" / "detector_probe.csv")
    args = ap.parse_args()
    scorers = {}
    if args.fakespot:
        scorers["fakespot"] = fakespot_scorer(args.fakespot)
    if args.desklib:
        scorers["desklib"] = desklib_scorer(args.desklib)
    rows = []
    for d in load_docs(split=args.split):
        row = {"file": d.file, "label": d.label, "genre": d.genre, "model": d.model or "human", "variant": d.variant}
        for name, fn in scorers.items():
            row[name] = fn(d.text)
        rows.append(row)
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with args.csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} texts ({args.split}): {sum(r['label'] == 'human' for r in rows)} human, "
          f"{sum(r['label'] == 'llm' for r in rows)} model")
    for name in scorers:
        report(name, rows)


if __name__ == "__main__":
    main()
