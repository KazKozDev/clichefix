# Coding agents: plugin, rule, MCP

Three ways to let an agent check its own prose. All of them run clichefix on your machine; no text is sent anywhere.

## Claude Code: plugin

The repository is also a plugin marketplace (`.claude-plugin/marketplace.json`) with one plugin (`plugins/clichefix`):
a skill that tells the agent when and how to check prose, and the MCP server (`clichefix mcp`, see [mcp.md](mcp.md)).

```bash
pip install git+https://github.com/KazKozDev/clichefix    # the plugin's MCP server runs `clichefix mcp`, so it must be on PATH
claude plugin marketplace add KazKozDev/clichefix
claude plugin install clichefix@clichefix
```

Tried on 11 December 2026: `marketplace add` and `install` from GitHub worked and the plugin showed as enabled. `claude plugin validate` passes for the marketplace and the plugin.

## Cursor: rule and MCP

```bash
clichefix init --cursor      # writes .cursor/rules/clichefix.mdc (the agent decides when it applies)
```

For the MCP tools, add to `.cursor/mcp.json` (project) or `~/.cursor/mcp.json` (global):

```json
{"mcpServers": {"clichefix": {"command": "clichefix", "args": ["mcp"]}}}
```

Not tried in Cursor itself: the file formats come from Cursor's public docs and community guides.

## Any agent: AGENTS.md

`clichefix init` writes `.clichefix.toml` and a short, refreshable block in `AGENTS.md` (use `--agents-file CLAUDE.md`
for Claude Code). The block tells the agent to run `clichefix check` before it finishes prose.
