# MCP server

`clichefix mcp` runs clichefix as a [Model Context Protocol](https://modelcontextprotocol.io) server over stdio, so a coding
agent (Claude Code, Cursor, any MCP client) can check its own prose. It has no extra dependencies and works offline:
no text leaves your machine.

Add it to a client, for example in Claude Code:

```bash
claude mcp add clichefix -- clichefix mcp
```

or in a JSON config:

```json
{"mcpServers": {"clichefix": {"command": "clichefix", "args": ["mcp"]}}}
```

| Tool | What it does |
|---|---|
| `check` | `text`, optional `mode`, `min_weight`. Score, label and every flagged place with the reason and a suggestion (the same JSON as `clichefix check --json`). |
| `explain` | `marker`: a marker id from a hit (`lex-delve`) or a word. Why it is flagged, weight, evidence grade, example, suggestion. |
| `anti_prompt` | `text`: an "avoid these" block built from what the check found, to paste into the next prompt. |
| `fix` | `text`, optional `words`: the safe mechanical fixes, and with `words` the plain-word swaps. Returns the new text. |

Errors (empty text, unknown tool, unknown marker) come back as a tool result with `isError: true`, never as a crash.
Texts over 400,000 characters are refused. Tested with a real subprocess in `tests/test_mcp_server.py`; not yet tried in
a particular MCP client.
