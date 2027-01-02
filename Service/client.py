"""One catalog for CLI and MCP. Mode changes are not exposed on this socket."""

import argparse
import base64
import json
import socket
import sys
from pathlib import Path

from catalog import TOOLS, VERSION, WRITES, validate

from service import SOCKET


def call(name, args):
    checked = validate(name, args)
    if name == "case_lab":
        from case_lab import review

        return review(checked, "ios")
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(45)
        try:
            sock.connect(str(Path(SOCKET).with_name(args.get("window_id", "main") + ".sock")))
        except OSError:
            raise RuntimeError("Start Mirror Copilot for iOS first")
        sock.sendall(json.dumps(dict(name=name, args=args)).encode() + b"\n")
        reply = json.loads(sock.makefile("rb").readline(32 * 1024 * 1024))
    if set(reply) == {"error"}:
        raise RuntimeError(reply["error"])
    return reply


def mcp(request, lite):
    method = request["method"]
    p = request.get("params", {})
    if method == "initialize":
        version = p.get("protocolVersion")
        if version not in ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"):
            version = "2025-06-18"
        return dict(
            protocolVersion=version,
            capabilities={"tools": {}},
            serverInfo=dict(name="ios-copilot", version=VERSION),
        )
    if method == "ping":
        return {}
    catalog = {k: v for k, v in TOOLS.items() if not lite or (k not in WRITES and k != "case_lab")}
    if method == "tools/list":
        return dict(tools=list(catalog.values()))
    if method != "tools/call":
        raise ValueError("Unknown method")
    try:
        name = p["name"].removeprefix("mirror_")
        if name not in catalog or p["name"] != catalog[name]["name"]:
            raise PermissionError("Tool unavailable")
        result = call(name, p.get("arguments", {}))
        if lite and name == "capabilities":
            result["tools"] = [t["name"] for t in catalog.values()]
        content = []
        if name in ("screenshot", "timeline") and "data" in result:
            content.append(dict(type="image", mimeType=result["mimeType"], data=result.pop("data")))
        content.append(dict(type="text", text=json.dumps(result, ensure_ascii=False)))
        return dict(content=content, isError=False)
    except Exception as exc:
        return dict(content=[dict(type="text", text=str(exc))], isError=True)


def serve(lite):
    for line in sys.stdin:
        response = {"jsonrpc": "2.0", "id": None}
        try:
            req = json.loads(line)
            if "id" not in req:
                continue
            response["id"] = req["id"]
            response["result"] = mcp(req, lite)
        except Exception as exc:
            response["error"] = dict(code=-32601, message=str(exc))
        print(json.dumps(response, ensure_ascii=False), flush=True)


def load(file):
    if file.stat().st_size > 1048576:
        raise ValueError("Expected JSON up to 1 MiB")
    return json.loads(file.read_text())


def cli():
    parser = argparse.ArgumentParser(prog="ios-copilot")
    parser.add_argument("--window", default="main")
    parser.add_argument("--device")
    parser.add_argument("--json", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("mcp").add_argument("--lite", action="store_true")
    for cmd in (
        "tools",
        "capabilities",
        "windows",
        "devices",
        "status",
        "diagnose",
        "inspect",
        "ocr",
        "stream-health",
    ):
        sub.add_parser(cmd)
    sub.choices["ocr"].add_argument("--region", nargs=4, type=int)
    sub.add_parser("ui-state").add_argument("--contains")
    for cmd in ("find", "wait-text", "click-text", "send-text"):
        p = sub.add_parser(cmd)
        p.add_argument("text")
        if cmd == "click-text":
            p.add_argument("--verify-text")
    for cmd in ("tap", "swipe"):
        p = sub.add_parser(cmd)
        for k in ["x", "y"] + (["end_x", "end_y"] if cmd == "swipe" else []):
            p.add_argument(k, type=int)
        p.add_argument("--duration-ms", type=int)
    shot = sub.add_parser("screenshot")
    shot.add_argument("--mode", choices=["preview", "detail", "png"], default="png")
    shot.add_argument("-o", "--output", type=Path)
    sub.add_parser("speed-status")
    for command in ("speed-stop", "speed-release", "speed-set"):
        speed = sub.add_parser(command)
        speed.add_argument("run_id")
    for key in ("down-kbps", "up-kbps", "delay-ms", "seconds"):
        speed.add_argument("--" + key, type=int, required=True)
    record = sub.add_parser("case-record-start")
    record.add_argument("package")
    record.add_argument("--semantic", action="store_true")
    sub.add_parser("case-record-stop").add_argument("-o", "--output", type=Path)
    sub.add_parser("run-case").add_argument("file", type=Path)
    replay = sub.add_parser("regression-start")
    replay.add_argument("file", type=Path)
    replay.add_argument("--matrix", action="store_true")
    replay.add_argument("--video", action="store_true")
    replay.add_argument("--metrics", action="store_true")
    replay.add_argument("--rounds", type=int, default=1)
    replay.add_argument("--confirm", action="store_true", required=True)
    replay.add_argument("--baseline", type=Path)
    sub.add_parser("regression-compare").add_argument("reports", type=Path, nargs="+")
    sub.add_parser("runtime").add_argument("package")
    profile = sub.add_parser("profile-start")
    profile.add_argument("package")
    for opt in ["--seconds", "--interval-s", "--trace-seconds"]:
        profile.add_argument(opt, type=int)
    profile.add_argument("--archive", action="store_true")
    for cmd in ("profile-status", "profile-stop", "profile-report"):
        sub.add_parser(cmd).add_argument("run_id")
    report = sub.choices["profile-report"]
    report.add_argument("--format", choices=["json", "html"])
    report.add_argument("-o", "--output", type=Path)
    raw = sub.add_parser("call")
    raw.add_argument("tool")
    raw.add_argument("arguments", nargs="?", default="{}")
    raw.add_argument("-o", "--output", type=Path)
    # Keep the typed shortcuts and expose every remaining catalog tool by name.
    aliases = {}
    for key, entry in TOOLS.items():
        alias = key.replace("_", "-")
        if alias in sub.choices:
            continue
        aliases[alias] = key
        command = sub.add_parser(alias, help=entry["description"])
        command.add_argument("arguments", nargs="?", default="{}", help="JSON object")
        command.add_argument("-o", "--output", type=Path)
    for p in sub.choices.values():
        p.add_argument("--json", action="store_true")
    a = {k: v for k, v in vars(parser.parse_args()).items() if v is not None}
    cmd = a.pop("cmd")
    if cmd == "mcp":
        return serve(a["lite"])
    if cmd == "tools":
        return list(TOOLS.values())
    window = a.pop("window")
    device = a.pop("device", None)
    if device and device != call("status", {"window_id": window})["serial"]:
        raise ValueError("Device does not match current window")
    a.pop("json")
    out = a.pop("output", None)
    if out and out.exists():
        raise FileExistsError(out)
    name = cmd.replace("-", "_") if cmd != "find" else "find_text"
    if cmd in aliases:
        name = aliases[cmd]
        a = json.loads(a["arguments"])
    if cmd == "call":
        name = a["tool"].removeprefix("mirror_")
        a = json.loads(a["arguments"])
    if cmd == "run-case":
        a = load(a["file"])
    if cmd == "regression-start":
        a["plan"] = load(a.pop("file"))
        if "baseline" in a:
            data = load(a["baseline"])
            a["baseline"] = data.get("baseline", data)
    if cmd == "regression-compare":
        a = dict(baselines=[d.get("baseline", d) for d in map(load, a["reports"])])
    result = call(name, dict(a, window_id=window))
    if name in ("screenshot", "timeline") and "data" in result:
        out = out or Path("screen." + ("png" if result["mimeType"] == "image/png" else "jpg"))
        with out.open("xb") as f:
            f.write(base64.b64decode(result.pop("data")))
        result["path"] = str(out)
    elif out:
        with out.open("x") as f:
            if "html" in result:
                f.write(result["html"])
            else:
                json.dump(result.get("plan", result), f, ensure_ascii=False, indent=2)
    return result


if __name__ == "__main__":
    import os

    os.umask(0o077)
    try:
        if sys.argv[1:2] == ["lab"]:
            from case_lab import offline

            offline(sys.argv[2:], "ios")
            sys.exit(0)
        data = cli()
        if data is not None:
            print(json.dumps(data, ensure_ascii=False))
    except Exception as exc:
        print(json.dumps(dict(error=str(exc)), ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
