"""End-to-end iPhone checks. No mock server or canned screen data."""

import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

EXE = Path("build/ios-copilot").resolve()
RESOURCES = EXE.parents[1] / "Resources"
BUNDLE = "io.github.soloong.mirrorfixture"
udid, runtime = sys.argv[1:]


def check(value, message):
    if not value:
        raise RuntimeError(message)
    print("PASS", message)


def desktop(cmd, **args):
    process.stdin.write(json.dumps(dict(cmd=cmd, **args)) + "\n")
    process.stdin.flush()
    response = json.loads(process.stdout.readline())
    if response.get("error"):
        raise RuntimeError(response["error"])
    return response


def cli(*args, stdin=None, denied=False):
    p = subprocess.run(
        [str(EXE), *args], text=True, capture_output=True, input=stdin, env=env, timeout=50
    )
    if denied:
        check(p.returncode == 1 and "Automation" in p.stderr, "Watch mode blocks CLI input")
        return
    if p.returncode:
        raise RuntimeError(f"{args[0]}: {p.stderr[:600]}")
    return json.loads(p.stdout)


def mcp(name, args, lite=False):
    call = dict(
        jsonrpc="2.0",
        id=1,
        method="tools/call",
        params={"name": "mirror_" + name, "arguments": args},
    )
    result = cli("mcp", *(["--lite"] if lite else []), stdin=json.dumps(call) + "\n")["result"]
    if lite:
        check(
            result["isError"] and "unavailable" in result["content"][0]["text"],
            "Lite rejects input during Automation",
        )
        return
    if result["isError"]:
        raise RuntimeError(str(result["content"])[:500])
    return json.loads(result["content"][-1]["text"])


def run():
    desktop("connect", serial="localhost")
    for _ in range(125):
        frame = desktop("frame")
        if frame["connected"] and frame["seq"] >= 2 and frame["health"]["source"] == "MJPEG":
            break
        time.sleep(0.2)
    check(frame["connected"], f"Fresh screen on {runtime}")
    print("Stream", frame["health"])
    video = frame["health"]["source"] == "MJPEG"
    cli("tap", "1", "1", denied=True)
    desktop("enable")
    # Runner startup and session creation can change the active app.
    subprocess.run(["xcrun", "simctl", "launch", udid, BUNDLE], check=True)
    time.sleep(2)
    check(cli("runtime", BUNDLE)["pid"] > 0, "Fixture in foreground")
    check(cli("ui-state", "--contains", "Ready")["nodes"], "Accessibility tree contains Ready")
    frame = desktop("frame")
    Path("build/before.jpg").write_bytes(base64.b64decode(frame["image"]))
    ocr = mcp("ocr", {})
    lines = [row["text"] for row in ocr["lines"]]
    print("OCR", lines)
    check(any("mirror" in t.lower() for t in lines), "Vision reads the app title")
    point = dict(x=ocr["width"] // 2, y=ocr["height"] // 2)
    mcp("tap", point, lite=True)
    cli("case-record-start", BUNDLE)
    check(mcp("tap", point)["sent"], "Full MCP tap")
    expect = dict(conditions=[{"ui": "Passed", "exact": True}], timeout_ms=10000)
    check(mcp("wait_visual", expect)["matched"], "Tap changed Ready to Passed")
    plan = cli("case-record-stop")["plan"]
    check(len(plan["steps"]) == 1 and plan["steps"][0]["action"] == "tap", "Captured one gesture")
    step = plan["steps"][0]
    check(
        (step["x"], step["y"]) == (point["x"], point["y"]) and plan["package"] == BUNDLE,
        "Recorded target and coordinates",
    )
    step["expect"] = dict(conditions=[{"ui": "Ready", "exact": True}], timeout_ms=10000)
    rid = mcp("regression_start", dict(plan=plan, rounds=1, confirm=True))["run_id"]
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        report = cli("profile-report", rid)
        if report["state"] != "running":
            break
        time.sleep(0.5)
    print("Replay", report)
    check(report.get("verdict") == "passed" and report["sent"] == 1, "Replay restored Ready")
    desktop("revoke")
    cli("tap", "1", "1", denied=True)
    result = dict(runtime=runtime, health=cli("stream-health"), report=report, ocr=lines)
    Path("build/iphone.json").write_text(json.dumps(result, indent=2))
    desktop("disconnect")
    check(video, "WDA MJPEG stream " + str(frame["health"]))


with tempfile.TemporaryDirectory(dir="/tmp") as home:
    env = dict(os.environ, HOME=home, IOS_READER=str(EXE))
    process = subprocess.Popen(
        [str(RESOURCES / "python/bin/python3"), "-B", str(RESOURCES / "Service/service.py")],
        env=env,
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        run()
    finally:
        process.stdin.close()
        process.wait(timeout=20)
