"""Print a read-only MCP configuration. Never write to a client's settings."""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def locate(root):
    name = "Mirror Copilot for iOS.app"
    binary = "Contents/MacOS/ios-copilot"
    fallback = root / "build/ios-copilot"
    for folder in (Path.home() / "Applications", Path("/Applications")):
        path = folder / name / binary
        if path.is_file():
            return path
    return fallback if fallback.is_file() else None


def command(path):
    return [str(path), "mcp", "--lite"]


def check_catalog(cmd):
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    reply = subprocess.run(cmd, text=True, input=json.dumps(request) + "\n",
                           capture_output=True, timeout=15, check=True)
    tools = json.loads(reply.stdout)["result"]["tools"]
    names = {tool["name"] for tool in tools}
    if "mirror_ocr" not in names or names.intersection({"mirror_tap", "mirror_swipe", "mirror_send_text"}):
        raise ValueError("unexpected Lite tool catalog")
    return len(names)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("format", choices=["json", "codex", "vscode"], nargs="?", default="json")
    args = parser.parse_args()
    path = locate(Path(__file__).resolve().parents[1])
    if path is None:
        sys.exit("Install the desktop app or build it from this checkout first.")
    cmd = command(path.absolute())
    try:
        size = check_catalog(cmd)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"Cannot verify the Lite tool list. Check your installation. {exc}")
    print(f"Lite catalog verified ({size} tools). Device connection not checked.", file=sys.stderr)
    key = "ios_copilot_lite"
    if args.format == "codex":
        print(f"[mcp_servers.{key}]")
        print("command = " + json.dumps(cmd[0], ensure_ascii=False))
        print("args = " + json.dumps(cmd[1:], ensure_ascii=False))
    else:
        section = "servers" if args.format == "vscode" else "mcpServers"
        config = {"command": cmd[0], "args": cmd[1:]}
        print(json.dumps({section: {key: config}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
