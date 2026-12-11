"""Optional ready-made AI-text classifier (extra: `clichefix[classifier]`). Off by default.

It reads the whole text and returns one number, the model's estimate that the text is AI-written. It does
NOT change the score: the score stays explainable (every point comes from a word or a pattern you can see),
this number is a black box and is reported next to it. Any Hugging Face sequence-classification model with
a `Human` and an `AI` label works; the default is Fakespot's RoBERTa-base detector (Apache-2.0, ~0.5 GB).

On the dev part of the eval corpus that model got AUC 0.67 (13% of human texts and 45% of model texts above
0.5); it missed some models completely (GPT-5/6 texts looked human to it) and is weak on formal prose.
Treat it as a hint, never as proof of authorship. Nothing is downloaded by clichefix: pass the model's folder
or have it in the Hugging Face cache, otherwise `ClassifierUnavailable` is raised.
"""

from __future__ import annotations

import re
from functools import lru_cache
from html import unescape
from pathlib import Path

from ._text import words

DEFAULT_MODEL = "fakespot-ai/roberta-base-ai-text-detection-v1"
MIN_WORDS = 50  # shorter texts: the model card says accuracy improves with length
MAX_TOKENS = 512
INSTALL_HINT = ("the classifier needs torch, transformers and a model on disk: pip install 'clichefix[classifier]', "
                f"then download {DEFAULT_MODEL} from Hugging Face (about 0.5 GB) or pass --classifier-model DIR")


class ClassifierUnavailable(RuntimeError):
    pass


def clean_text(t: str) -> str:
    """Markdown and HTML stripped, as the model card recommends (re-implemented from its utils.py)."""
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
    return re.sub(" +", " ", t).strip()


@lru_cache(maxsize=2)
def load(name: str = DEFAULT_MODEL):
    try:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except ImportError as exc:
        raise ClassifierUnavailable(INSTALL_HINT) from exc
    try:  # never download: the name must be a folder or already in the cache
        tok = AutoTokenizer.from_pretrained(name, local_files_only=True)
        model = AutoModelForSequenceClassification.from_pretrained(name, local_files_only=True)
    except (OSError, ValueError) as exc:
        raise ClassifierUnavailable(f"classifier model {name!r} not found. {INSTALL_HINT}") from exc
    labels = {int(i): str(v).lower() for i, v in model.config.id2label.items()}
    ai = next((i for i, v in labels.items() if v in ("ai", "label_1", "fake", "generated", "machine")), None)
    if ai is None:
        raise ClassifierUnavailable(f"cannot tell which label of {name!r} means AI: {labels}")
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    model.to(device).eval()  # type: ignore[arg-type]
    return tok, model, device, ai


def probability(text: str, name: str = DEFAULT_MODEL) -> float | None:
    """Estimated probability (0..1) that `text` is AI-written; None when the text is too short."""
    cleaned = clean_text(text)
    if len(words(cleaned)) < MIN_WORDS:
        return None
    tok, model, device, ai = load(str(Path(name)) if Path(name).is_dir() else name)  # raises ClassifierUnavailable without torch
    import torch

    enc = tok(cleaned, truncation=True, max_length=MAX_TOKENS, return_tensors="pt").to(device)
    with torch.no_grad():
        return float(torch.softmax(model(**enc).logits, dim=-1)[0, ai])
