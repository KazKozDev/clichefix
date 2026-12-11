"""Predictability of a text under a small local language model (a measuring tool for the evaluation; not part of clichefix itself).

Idea (GLTR, DetectGPT line of work): model text is more predictable than human text, so its
perplexity is lower and the per-token surprise varies less ("burstiness"). Pangram and others call
perplexity/burstiness detectors unreliable (false positives on formal, famous or non-native text),
so it is not used in the score (see docs/detectors.md for the numbers).

Needs `torch`, `transformers` and a causal language model on disk or in the Hugging Face cache.
The default is GPT-2 small (`gpt2`, about 550 MB). A directory path also works. Nothing is
downloaded by clichefix itself: with the model missing it raises `PerplexityUnavailable`.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_MODEL = "gpt2"
MIN_WORDS = 100
MAX_TOKENS = 2048  # only the head of a long text is scored, to bound time
CHUNK = 512
INSTALL_HINT = ("perplexity needs torch, transformers and a local language model: "
                "pip install torch transformers and put GPT-2 small in the Hugging Face cache "
                "(or pass a model directory)")


class PerplexityUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Stats:
    tokens: int
    perplexity: float   # exp(mean token surprise)
    surprise_std: float  # std of token surprise, in nats ("burstiness")
    top10_share: float  # share of tokens that were among the model's 10 likeliest guesses


@lru_cache(maxsize=2)
def load_model(name: str = DEFAULT_MODEL):
    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as exc:
        raise PerplexityUnavailable(INSTALL_HINT) from exc
    local_only = not Path(name).is_dir()  # never download: a name must already be in the HF cache
    try:
        tok = AutoTokenizer.from_pretrained(name, local_files_only=local_only)
        model = AutoModelForCausalLM.from_pretrained(name, local_files_only=local_only, dtype=torch.bfloat16)  # half the memory
    except (OSError, ValueError) as exc:
        raise PerplexityUnavailable(f"language model {name!r} not found. {INSTALL_HINT}") from exc
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    model.to(device).eval()  # type: ignore[arg-type]
    return tok, model, device


_MD_LINE = re.compile(r"^\s*(?:#{1,6}\s+|[-*+•]\s+|\d+[.)]\s+|>\s?)", re.MULTILINE)
_MD_INLINE = re.compile(r"(\*\*|__|\*|`|~~)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_PLACEHOLDER = re.compile(r"\[[^\]\n]{1,40}\]")


def normalize(text: str) -> str:
    """Remove what a 2019 language model finds odd but that says nothing about style: Markdown marks,
    template placeholders, curly quotes, long dashes (typography is scored by other detectors)."""
    text = _LINK.sub(r"\1", text)
    text = _PLACEHOLDER.sub("", text)
    text = _MD_LINE.sub("", text)
    text = _MD_INLINE.sub("", text)
    text = text.translate({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0x2013: "-", 0x2014: "-", 0x2026: "..."})
    text = re.sub(r"\s*-\s*(?=\S)", " - ", text) if "—" in text else text
    return re.sub(r"[ \t]+", " ", text).strip()


def measure(text: str, name: str = DEFAULT_MODEL) -> Stats | None:
    """Token surprise statistics of `text` (None if it has no tokens)."""
    import torch

    tok, model, device = load_model(name)
    ids = tok(normalize(text), return_tensors="pt", truncation=False)["input_ids"][0][:MAX_TOKENS]
    if len(ids) < 2:
        return None
    bos = tok.bos_token_id if tok.bos_token_id is not None else tok.eos_token_id
    surprises: list[float] = []
    top10 = 0
    with torch.no_grad():
        for i in range(0, len(ids), CHUNK):
            chunk = ids[i:i + CHUNK]
            inp = torch.cat([torch.tensor([bos]), chunk]).unsqueeze(0).to(device)
            logits = model(inp).logits[0, :-1].float()
            logp = torch.log_softmax(logits, dim=-1)
            target = chunk.to(device)
            tok_logp = logp.gather(1, target.unsqueeze(1)).squeeze(1)
            surprises += (-tok_logp).tolist()
            rank = (logp > tok_logp.unsqueeze(1)).sum(dim=1)
            top10 += int((rank < 10).sum())
    n = len(surprises)
    mean = sum(surprises) / n
    var = sum((s - mean) ** 2 for s in surprises) / n
    return Stats(tokens=n, perplexity=math.exp(mean), surprise_std=math.sqrt(var), top10_share=top10 / n)
