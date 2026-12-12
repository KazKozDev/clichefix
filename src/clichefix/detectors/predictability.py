"""Optional predictability number (Binoculars; Hans et al., ICML 2024). Off by default.

Two small language models read the text. The first one (the observer) says how surprised it is by each word; the
second (the performer) says what the observer should have expected. The score is the first divided by the second:
LOW means the text is as predictable as model text is, HIGH means it holds surprises. It is the best single
number we measured for "generic, expected wording" (AUC 0.93 on the dev part of the corpus and 0.89 on the held-back
part, docs/corpus-checks.md), and the closest stand-in for "no thoughts of its own" that rules cannot judge.

It does NOT change the score: the score stays explainable, this number comes from two black boxes and is
reported next to it. It reads the text with both models in memory (about 10 GB for the default pair), so it is
slow and heavy, and it needs `clichefix[classifier]` (torch and transformers). Both models must share one
tokenizer. Nothing is downloaded by clichefix: pass folders or have the models in the Hugging Face cache,
otherwise `PredictabilityUnavailable` is raised.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_OBSERVER = "Qwen/Qwen3.5-4B-Base"
DEFAULT_PERFORMER = "Qwen/Qwen3.5-0.8B-Base"  # a smaller sibling; the paper pairs a base model with its instruct version
MIN_WORDS = 100  # shorter texts give a very noisy number
MAX_TOKENS = 2048  # only the head of a long text is scored, to bound time
CHUNK = 512
INSTALL_HINT = ("predictability needs torch, transformers and two language models that share one tokenizer: "
                f"pip install 'clichefix[classifier]', then have {DEFAULT_OBSERVER} and {DEFAULT_PERFORMER} in the "
                "Hugging Face cache (about 10 GB) or pass --predictability-models OBSERVER PERFORMER")


class PredictabilityUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class BinocularsStats:
    tokens: int
    log_ppl: float        # the observer's mean surprise on the text (log perplexity)
    cross_log_ppl: float  # mean cross-entropy of the observer against the performer's guesses
    score: float          # log_ppl / cross_log_ppl; low = model-like


_MD_LINE = re.compile(r"^\s*(?:#{1,6}\s+|[-*+•]\s+|\d+[.)]\s+|>\s?)", re.MULTILINE)
_MD_INLINE = re.compile(r"(\*\*|__|\*|`|~~)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_PLACEHOLDER = re.compile(r"\[[^\]\n]{1,40}\]")


def normalize(text: str) -> str:
    """Remove what a language model finds odd but that says nothing about style: Markdown marks,
    template placeholders, curly quotes, long dashes (typography is scored by other detectors)."""
    text = _LINK.sub(r"\1", text)
    text = _PLACEHOLDER.sub("", text)
    text = _MD_LINE.sub("", text)
    text = _MD_INLINE.sub("", text)
    text = text.translate({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0x2013: "-", 0x2014: "-", 0x2026: "..."})
    text = re.sub(r"\s*-\s*(?=\S)", " - ", text) if "—" in text else text
    return re.sub(r"[ \t]+", " ", text).strip()


@lru_cache(maxsize=2)
def load_model(name: str):
    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as exc:
        raise PredictabilityUnavailable(INSTALL_HINT) from exc
    local_only = not Path(name).is_dir()  # never download: a name must already be in the HF cache
    try:
        tok = AutoTokenizer.from_pretrained(name, local_files_only=local_only)
        model = AutoModelForCausalLM.from_pretrained(name, local_files_only=local_only, dtype=torch.bfloat16)  # half the memory
    except (OSError, ValueError) as exc:
        raise PredictabilityUnavailable(f"language model {name!r} not found. {INSTALL_HINT}") from exc
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    model.to(device).eval()  # type: ignore[arg-type]
    return tok, model, device


def binoculars_terms(observer_logits, performer_logits, targets) -> tuple[float, float]:
    """Mean surprise of `targets` under the observer, and mean cross-entropy between the performer's
    next-token distribution and the observer's, over all positions. Logits are (positions, vocabulary)."""
    import torch

    observer_logp = torch.log_softmax(observer_logits.float(), dim=-1)
    performer_p = torch.softmax(performer_logits.float(), dim=-1)
    surprise = -observer_logp.gather(1, targets.unsqueeze(1)).squeeze(1)
    cross = -(performer_p * observer_logp).sum(dim=-1)
    return float(surprise.mean()), float(cross.mean())


def binoculars_score(log_ppl: float, cross_log_ppl: float) -> float:
    if cross_log_ppl <= 0:
        raise ValueError("cross-perplexity must be positive")
    return log_ppl / cross_log_ppl


def measure_binoculars(text: str, observer: str, performer: str) -> BinocularsStats | None:
    """Binoculars score of `text` with two models that share one tokenizer (None if it has no tokens).

    Needs both models in memory. The paper pairs a base model (observer) with its instruct version
    (performer); a pair of different sizes of one family also works but was not tested by the authors."""
    tok, obs_model, device = load_model(observer)  # first: it turns a missing torch or model into PredictabilityUnavailable
    perf_tok, perf_model, perf_device = load_model(performer)
    import torch

    clean = normalize(text)
    ids = tok(clean, return_tensors="pt", truncation=False)["input_ids"][0][:MAX_TOKENS]
    perf_ids = perf_tok(clean, return_tensors="pt", truncation=False)["input_ids"][0][:MAX_TOKENS]
    if not torch.equal(ids, perf_ids):
        raise PredictabilityUnavailable(f"{observer!r} and {performer!r} split text into different tokens")
    if len(ids) < 2:
        return None
    bos = tok.bos_token_id if tok.bos_token_id is not None else tok.eos_token_id
    surprise_sum = cross_sum = 0.0
    with torch.no_grad():
        for i in range(0, len(ids), CHUNK):
            chunk = ids[i:i + CHUNK]
            inp = torch.cat([torch.tensor([bos]), chunk]).unsqueeze(0)
            obs_logits = obs_model(inp.to(device)).logits[0, :-1].float().cpu()
            perf_logits = perf_model(inp.to(perf_device)).logits[0, :-1].float().cpu()
            surprise, cross = binoculars_terms(obs_logits, perf_logits, chunk)
            surprise_sum += surprise * len(chunk)
            cross_sum += cross * len(chunk)
    n = len(ids)
    log_ppl, cross_log_ppl = surprise_sum / n, cross_sum / n
    return BinocularsStats(tokens=n, log_ppl=log_ppl, cross_log_ppl=cross_log_ppl,
                           score=binoculars_score(log_ppl, cross_log_ppl))


def score(text: str, observer: str = DEFAULT_OBSERVER, performer: str = DEFAULT_PERFORMER) -> float | None:
    """The Binoculars score of `text`, or None when the text has no tokens. Raises PredictabilityUnavailable
    without torch or when a model is missing. The caller decides whether the text is long enough (MIN_WORDS)."""
    stats = measure_binoculars(text, observer, performer)
    return None if stats is None else stats.score
