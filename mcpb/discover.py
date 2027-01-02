"""Run from the repository root. Use --write to refresh the public tool lists."""
import json
from pathlib import Path
import subprocess
import sys

CLIENT = [sys.executable, "-B", "Service/client.py", "mcp"]
VERSION = json.loads(Path("server.json").read_text())["version"]


def discover(command):
    requests = [
        dict(jsonrpc="2.0", id=1, method="initialize", params={
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "catalog-check", "version": "1"},
        }),
        dict(jsonrpc="2.0", method="notifications/initialized"),
        dict(jsonrpc="2.0", id=2, method="tools/list"),
    ]
    data = "".join(json.dumps(row) + "\n" for row in requests)
    run = subprocess.run(command, input=data, text=True, capture_output=True,
                         timeout=15, check=True, encoding="utf-8")
    replies = {r["id"]: r["result"] for r in map(json.loads, run.stdout.splitlines())}
    if replies[1]["serverInfo"]["version"] != VERSION:
        sys.exit(f"Version mismatch in {command}")
    tools = replies[2]["tools"]
    if not tools or len({t["name"] for t in tools}) != len(tools):
        sys.exit(f"Empty or duplicate tools in {command}")
    return tools


def sync(path, tools):
    catalog = dict(version=VERSION, tools=tools)
    if sys.argv[1:] == ["--write"]:
        path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    elif not path.exists() or json.loads(path.read_text(encoding="utf-8")) != catalog:
        sys.exit(f"Stale {path}. Run python3 -B mcpb/discover.py --write")


lite = discover(CLIENT + ["--lite"])
full = discover(CLIENT)
readonly = {t["name"] for t in full if t.get("annotations", {}).get("readOnlyHint") is True}
if any(t["name"] not in readonly or t["annotations"]["readOnlyHint"] is not True for t in lite):
    sys.exit("Lite contains a tool without matching read-only hints")
lite_names = {t["name"] for t in lite}
for tool in full:
    expected = tool["name"] in lite_names or tool["name"] == "mirror_case_lab"
    if tool["annotations"]["readOnlyHint"] is not expected:
        sys.exit(f"Incorrect readOnlyHint for {tool['name']}")
sync(Path("mcpb/catalog.json"), lite)
sync(Path("docs/tools.json"), full)
if discover(["node", "mcpb/index.cjs"]) != lite:
    sys.exit("Node Lite and Python Lite disagree")
print(f"Verified {len(lite)} Lite and {len(full)} Full tools")
