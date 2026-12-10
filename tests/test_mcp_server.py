import json
import subprocess
import sys

from clichefix import mcp_server


def rpc(*msgs):
    lines = "".join(json.dumps(m) + "\n" for m in msgs)
    out = subprocess.run([sys.executable, "-m", "clichefix", "mcp"], input=lines, capture_output=True, text=True,
                         timeout=60, check=True)
    return [json.loads(x) for x in out.stdout.splitlines()]


def call(name, **args):
    return {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": name, "arguments": args}}


def payload(resp):
    return json.loads(resp["result"]["content"][0]["text"])


def test_handshake_and_tool_list_over_a_real_process():
    out = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
              {"jsonrpc": "2.0", "method": "notifications/initialized"},
              {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
              {"jsonrpc": "2.0", "id": 3, "method": "ping"})
    assert [r["id"] for r in out] == [1, 2, 3]  # the notification got no reply
    assert out[0]["result"]["serverInfo"]["name"] == "clichefix"
    assert {t["name"] for t in out[1]["result"]["tools"]} == {"check", "explain", "anti_prompt", "fix"}


def test_check_explain_anti_prompt_fix():
    out = rpc(call("check", text="We delve into the rich tapestry of ideas."),
              call("explain", marker="lex-delve"), call("anti_prompt", text="We delve into the rich tapestry."),
              call("fix", text="We leverage it.\u200b", words=True))
    chk = payload(out[0])
    assert chk["score"] > 0 and any(m["marker_id"] == "lex-delve" for m in chk["matches"])
    assert payload(out[1])[0]["id"] == "lex-delve"
    assert "delve" in payload(out[2])["anti_prompt"].lower()
    assert payload(out[3])["text"] == "We use it."


def test_errors_are_reported_not_raised():
    out = rpc(call("check", text=""), call("nope"), call("explain", marker="zzzqqq"),
              {"jsonrpc": "2.0", "id": 4, "method": "no/such"})
    assert all(r["result"]["isError"] for r in out[:3]) and out[3]["error"]["code"] == -32601


def test_bad_json_gets_a_parse_error_and_the_server_keeps_going():
    out = subprocess.run([sys.executable, "-m", "clichefix", "mcp"], input='not json\n{"jsonrpc":"2.0","id":1,"method":"ping"}\n',
                         capture_output=True, text=True, timeout=60, check=True).stdout.splitlines()
    assert json.loads(out[0])["error"]["code"] == -32700 and json.loads(out[1])["id"] == 1


def test_handle_ignores_notifications():
    assert mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
