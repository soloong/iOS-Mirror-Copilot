"""Run the distributed MCP bundle with an isolated fake desktop socket."""

import json
import os
import socket
import subprocess
import tempfile
import threading
from pathlib import Path
from zipfile import ZipFile

with tempfile.TemporaryDirectory(dir="/tmp") as tmp, socket.socket(socket.AF_UNIX) as listener:
    bundle = Path(tmp) / "bundle"
    with ZipFile("build/ios-mirror-copilot-1.0.0.mcpb") as z:
        z.extractall(bundle)
    directory = Path(tmp) / "Library/Application Support/iOSMirrorCopilot"
    directory.mkdir(parents=True)
    listener.bind(str(directory / "main.sock"))
    listener.listen()
    listener.settimeout(12)
    seen = []

    def desktop():
        conn, _ = listener.accept()
        with conn:
            req = json.loads(conn.makefile("rb").readline())
            seen.append(req["name"])
            conn.sendall(b'{"mode":"watch"}\n')

    thread = threading.Thread(target=desktop)
    thread.start()

    def request(idx, method, **params):
        return json.dumps(dict(jsonrpc="2.0", method=method, id=idx, params=params)) + "\n"

    requests = (
        request(1, "initialize", protocolVersion="2025-06-18")
        + request(2, "tools/list")
        + request(3, "tools/call", name="mirror_tap", arguments=dict(x=0, y=0))
        + request(4, "tools/call", name="mirror_status", arguments={})
    )
    result = subprocess.run(
        ["node", str(bundle / "index.cjs")],
        env=dict(os.environ, HOME=tmp),
        input=requests,
        text=True,
        timeout=15,
        capture_output=True,
        check=True,
    )
    thread.join()
    hello, listing, blocked, status = [
        json.loads(line)["result"] for line in result.stdout.splitlines()
    ]
    assert hello["protocolVersion"] == "2025-06-18"
    assert len(listing["tools"]) == 22
    source = json.loads(Path("mcpb/catalog.json").read_text())["tools"]
    # The published 1.0.0 tools predate readOnlyHint.
    expected = {t["name"]: {k: v for k, v in t.items() if k != "annotations"} for t in source}
    assert {t["name"]: t for t in listing["tools"]} == expected
    assert blocked["isError"] and seen == ["status"]
    assert json.loads(status["content"][0]["text"])["mode"] == "watch"
    print("PASS: registry bundle reads status, blocks control and advertises only Lite")
