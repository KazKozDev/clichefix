"""The Claude Code plugin files are valid JSON and agree with each other and with the package."""

import json
from pathlib import Path

import clichefix

ROOT = Path(__file__).resolve().parents[1]


def _json(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def test_plugin_marketplace_and_mcp_files_agree():
    market = _json(".claude-plugin/marketplace.json")
    plugin = _json("plugins/clichefix/.claude-plugin/plugin.json")
    mcp = _json("plugins/clichefix/.mcp.json")
    entry = market["plugins"][0]
    assert entry["name"] == plugin["name"] == "clichefix"
    assert (ROOT / entry["source"]).is_dir() and (ROOT / entry["source"] / ".claude-plugin" / "plugin.json").is_file()
    assert plugin["version"] == clichefix.__version__
    assert mcp["clichefix"] == {"command": "clichefix", "args": ["mcp"]}


def test_skill_has_frontmatter_with_a_description():
    text = (ROOT / "plugins/clichefix/skills/clichefix/SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\n") and "\ndescription: " in text.split("\n---\n", 1)[0]
    for tool in ("check", "explain", "anti_prompt", "fix"):  # the tools it promises exist in the MCP server
        assert f"`{tool}`" in text
