---
description: Checks prose (docs, README, changelog, PR descriptions, commit messages, blog posts, emails) for stock LLM phrasing and helps rewrite it in plain words. Use when you write or edit text for people, when the user asks to make text sound less like AI, or before you finish a draft.
---

# clichefix: check your own prose

clichefix marks stock LLM phrasing (words like *delve* and *tapestry*, "it's not X, it's Y", stacked bold labels, summing-up
last paragraphs) and says why each place is flagged. It is an editing aid. It does not tell who wrote a text, and a low
score does not prove the text is good.

## When to use it

- You wrote or changed prose that a person will read: a README, docs page, changelog, PR description, commit message,
  blog post, email.
- The user asks for text that sounds less like AI, or asks what is wrong with a draft.
- Not for code, and not for text that is mostly quotes.

## How

The `clichefix` MCP server (installed with this plugin) gives you four tools:

1. `check` with `text` (and `mode`: `general`, `business`, `fiction`, `social`, `docs`). It returns a score 0-100, a label,
   and every flagged place with the reason and a suggestion.
2. `explain` with a marker id from a hit (for example `lex-delve`): why it is flagged and what to write instead.
3. `anti_prompt` with `text`: an "avoid these" block built from the findings; use it when you rewrite.
4. `fix` with `text` (and `words: true` for plain-word swaps): safe mechanical fixes such as invisible characters.

Without the MCP server, run the command line instead: `clichefix check FILE`, add `--format json` to read the findings,
`--mode docs` for Markdown docs, `--commit-msg` for a commit message.

## What to do with the result

1. Rewrite each flagged place in plain, specific words. Do not swap one stock phrase for another, and do not add new
   ones (no "seamless", "robust", "landscape").
2. Keep facts, numbers, names and links exactly as they were. If a flagged phrase is a product name, a quote or a
   technical term, leave it and say so.
3. Run `check` again. Aim for a lower score, not for zero: a few hits in a long text is normal.
4. Tell the user what changed and what you left alone. Never claim the text is "undetectable" or "human".

## Install

`pip install clichefix` (the plugin's MCP server runs the `clichefix` command), then add this repository as a plugin
marketplace in Claude Code and install the `clichefix` plugin from it.
