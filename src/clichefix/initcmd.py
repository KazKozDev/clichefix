"""`clichefix init`: a starter config file and a steering block for coding agents."""

from __future__ import annotations

from pathlib import Path

CONFIG_NAME = ".clichefix.toml"
BEGIN = "<!-- clichefix:begin (managed by `clichefix init`; edit outside this block) -->"
END = "<!-- clichefix:end -->"

CONFIG_TEMPLATE = """\
# clichefix settings. Every key is optional; see the README for the full list.
mode = "auto"              # general | academic | business | fiction | social | docs | auto (guess from the text)
# era = "gpt5"             # model era of your texts: older-style words count less
fail_above = 60            # `clichefix check` exits 1 above this score (CI, pre-commit)
skip_quotes = "block"      # none | block | all
# disable = ["lex-moreover", "format"]    # marker ids, categories, signal ids to ignore
# allow = ["robust", "game plan"]         # words and phrases that are never flagged
"""

AGENT_BLOCK = f"""\
{BEGIN}
## Writing prose with clichefix

When you write or edit prose in this repository (docs, README, changelog, PR descriptions), check it before you finish:

1. Run `clichefix check <file>`. It marks stock LLM phrasing and says why. Use `--format json` to read the findings.
2. Rewrite the flagged places in plain words. Do not swap one stock phrase for another.
3. `clichefix check <file> --anti-prompt` prints what to avoid next time. `clichefix check <file> --fix` applies the safe
   fixes (invisible characters, no-break spaces, tracking parameters).
4. Aim for a score below the `fail_above` value in `.clichefix.toml`. The score shows how templated the text sounds. It
   does not show who wrote it, and a low score does not prove the text is good.
{END}
"""


CURSOR_RULE_PATH = Path(".cursor") / "rules" / "clichefix.mdc"
CURSOR_MARK = "<!-- clichefix:managed -->"
CURSOR_RULE = f"""\
---
description: Check prose you write (docs, README, changelog, PR descriptions, commit messages) for stock LLM phrasing with clichefix and rewrite flagged places in plain words
globs:
alwaysApply: false
---
{CURSOR_MARK}
## Writing prose with clichefix

1. Run `clichefix check <file>` (or the `check` tool of the clichefix MCP server). Use `--format json` to read the findings.
2. Rewrite the flagged places in plain words. Do not swap one stock phrase for another.
3. Keep facts, numbers, names and links as they were.
4. The score shows how templated the text sounds, not who wrote it.
"""


def write_cursor_rule(folder: Path) -> str:
    """Write .cursor/rules/clichefix.mdc; an existing file that is not ours is left alone."""
    path = folder / CURSOR_RULE_PATH
    if path.exists() and CURSOR_MARK not in path.read_text(encoding="utf-8"):
        return f"kept {path} (it is not a clichefix file)"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == CURSOR_RULE:
        return f"{path} is up to date"
    path.write_text(CURSOR_RULE, encoding="utf-8")
    return f"wrote {path}"


def write_config(folder: Path, force: bool = False) -> str:
    path = folder / CONFIG_NAME
    if path.exists() and not force:
        return f"kept {path} (use --force to overwrite)"
    path.write_text(CONFIG_TEMPLATE, encoding="utf-8")
    return f"wrote {path}"


def _strip_block(text: str) -> str:
    if BEGIN in text and END in text:
        head, rest = text.split(BEGIN, 1)
        _, tail = rest.split(END, 1)
        return (head.rstrip("\n") + "\n\n" + tail.lstrip("\n")).strip("\n") + "\n" if (head + tail).strip() else ""
    return text


def write_agents(folder: Path, name: str = "AGENTS.md") -> str:
    """Add or refresh the managed block; the rest of the file is untouched."""
    path = folder / name
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    if BEGIN in old and END in old:
        head, rest = old.split(BEGIN, 1)
        _, tail = rest.split(END, 1)
        new = head + AGENT_BLOCK.rstrip("\n") + tail
        verb = "updated"
    else:
        new = (old.rstrip("\n") + "\n\n" if old.strip() else "") + AGENT_BLOCK
        verb = "added the block to" if old.strip() else "wrote"
    if new == old:
        return f"{path} is up to date"
    path.write_text(new, encoding="utf-8")
    return f"{verb} {path}"


def remove_agents(folder: Path, name: str = "AGENTS.md") -> str:
    path = folder / name
    if not path.exists() or BEGIN not in path.read_text(encoding="utf-8"):
        return f"no clichefix block in {path}"
    cleaned = _strip_block(path.read_text(encoding="utf-8"))
    if cleaned.strip():
        path.write_text(cleaned, encoding="utf-8")
        return f"removed the block from {path}"
    path.unlink()
    return f"removed {path} (it held only the block)"
