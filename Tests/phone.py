"""End-to-end iPhone checks. No mock server or canned screen data."""

import base64
import json
import os
import plistlib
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
        check(
            p.returncode == 1 and "Automation" in p.stderr, "Non-automation mode blocks CLI input"
        )
        return
    if p.returncode:
        raise RuntimeError(f"{args[0]}: {p.stderr[:600]}")
    return json.loads(p.stdout)


class AutomationRevoked(RuntimeError):
    pass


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
        if result["content"][0]["text"] == "Enable Automation in the desktop app first":
            raise AutomationRevoked(name)
        raise RuntimeError(str(result["content"])[:500])
    return json.loads(result["content"][-1]["text"])


def connect():
    desktop("connect", serial="localhost")
    for _ in range(125):
        frame = desktop("frame")
        if frame["connected"] and frame["seq"] >= 2 and frame["health"]["source"] == "MJPEG":
            break
        time.sleep(0.2)
    check(frame["connected"], f"Fresh screen on {runtime}")
    print("Stream", frame["health"])
    check(frame["health"]["source"] == "MJPEG", "WDA MJPEG stream")
    cli("tap", "1", "1", denied=True)
    check(frame["mode"] == "manual", "Manual on connect")
    check(not frame["archive"] and not frame["simulator_bound"], "No inherited privileges")
    desktop("enable")
    # Runner startup and session creation can change the active app.
    subprocess.run(["xcrun", "simctl", "launch", udid, BUNDLE], check=True)
    time.sleep(2)
    check(cli("runtime", BUNDLE)["pid"] > 0, "Fixture in foreground")


def run():
    connect()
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
    rid = mcp("regression_start", dict(plan=plan, rounds=1, confirm=True, metrics=True))["run_id"]
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        report = cli("profile-report", rid)
        if report["state"] != "running":
            break
        time.sleep(0.5)
    print("Replay", report)
    check(report.get("verdict") == "passed" and report["sent"] == 1, "Replay restored Ready")
    check(desktop("bind")["simulator"] == udid, "Verified simulator binding")
    metrics = cli("runtime", BUNDLE)
    check(metrics["rss_kib"] > 0 and metrics["cpu_percent"] >= 0, "Host process CPU and RSS")
    print("Process", metrics)
    region = [30, ocr["height"] // 3, 20, 20]
    check(
        mcp("find_color", dict(color="#FFFFFF", tolerance=30, region=region))["pixels"] == 400,
        "Region scan",
    )
    label = next(r for r in ocr["lines"] if "mirror" in r["text"].lower())
    x, y, w, h = label["box"]
    roi = [x - 12, y - 15, w + 24, h + 30]
    check(mcp("ocr", dict(region=roi))["lines"], "Local OCR")
    baseline = mcp("observe", dict(mode="baseline"))
    check(mcp("compare", dict(**baseline, region=roi, tolerance=10))["matched"], "Pixel comparison")
    check(
        mcp("find_image", dict(**baseline, region=roi, template=label["box"], tolerance=10))[
            "matched"
        ],
        "Template found",
    )
    check(
        mcp(
            "wait_visual",
            dict(conditions=[{"vision": dict(tool="compare", region=roi, tolerance=10)}]),
        )["matched"],
        "Visual assertion",
    )
    desktop("history", enabled=True)
    action = dict(action="tap", **point)
    mcp("act_and_verify", dict(action=action, expect=expect), lite=True)
    outcome = mcp("act_and_verify", dict(action=action, expect=expect))
    print("Verify", outcome)
    check(outcome["passed"], "Combined gesture and verification")
    history = mcp("timeline", {})
    check(
        history["frames"] and history["actions"] and history["bytes"] <= 16777216,
        "History and trajectory",
    )
    # The oldest capture can expire while the next MCP process starts.
    capture_id = history["frames"][-1]["capture_id"]
    older = mcp("timeline", dict(capture_id=capture_id, ocr=True))
    check(any("Mirror" in row["text"] for row in older["lines"]), "Historical OCR")
    desktop("history", enabled=False)
    check(not mcp("timeline", {})["frames"], "History erased")
    check(
        cli("observe", json.dumps(dict(mode="stable", region=roi, tolerance=10)))["matched"],
        "CLI observation",
    )
    desktop("archive")
    check(mcp("video_start", dict(seconds=60))["started"], "Video started")
    moved = mcp("act_and_verify", dict(action=action, expect=dict(mode="change", max_pixels=50)))
    print("Change", moved)
    check(moved["passed"], "Frame response")
    video_result = mcp("video_stop", {})
    check(video_result["bytes"] > 0, "Simulator MP4 " + video_result.get("reason", ""))
    check("lines" in mcp("read_log", dict(package=BUNDLE)), "App logs")
    check("reports" in mcp("crash_reports", dict(package=BUNDLE)), "Crash filter")
    check(report["baseline"]["rss_kib"] > 0, "Regression includes sampled metrics")
    check(mcp("observe", dict(mode="stable", region=roi, tolerance=10))["matched"], "Stable region")
    check("html" in mcp("profile_report", dict(run_id=rid, format="html")), "HTML report")
    swipe = dict(
        action="swipe",
        x=point["x"],
        y=int(ocr["height"] * 0.76),
        end_x=point["x"],
        end_y=point["y"],
        width=ocr["width"],
        height=ocr["height"],
        duration_ms=180,
        expect=dict(conditions=[dict(ui="Swiped up")], timeout_ms=8000),
    )
    sequence = mcp("sequence", dict(package=BUNDLE, steps=[swipe], confirm=True))
    for _ in range(30):
        seq = cli("profile-status", sequence["run_id"])
        if seq["state"] != "running":
            break
        time.sleep(0.2)
    check(seq.get("verdict") == "passed", "Sequence swipe and UI verification")
    check(mcp("tap", point)["sent"], "Run test after swiping")
    check(mcp("wait_visual", expect)["matched"], "Swipe preserved the Ready state")
    check(mcp("tap", point)["sent"], "Reset after swiping")
    check(mcp("wait_visual", step["expect"])["matched"], "Reset restored Ready")

    import zipfile
    import shutil

    cli("case-record-start", BUNDLE, "--semantic")
    for condition in (expect, step["expect"]):
        check(mcp("tap", point)["sent"], "Record button")
        check(mcp("wait_visual", condition)["matched"], "Recorded button response")
    auto = cli("case-record-stop")["plan"]
    check(
        all(s.get("target", {}).get("role") == "button" for s in auto["steps"])
        and len(auto["steps"]) == 2,
        "Semantic button binding",
    )

    def portable_run(expected):
        steps = [
            dict(action="swipe", relative=[0.17, 0.75, 0.17, 0.42], expect=swipe["expect"]),
            dict(action="tap", target=auto["steps"][0]["target"], expect=expect, wait_ms=8000),
            dict(
                action="tap",
                target={"ios_id": "Run test", "text": "Run test", "role": "button"},
                expect=dict(conditions=[dict(label=expected, exact=True)], timeout_ms=2000),
            ),
        ]
        if expected == "Ready":
            for text, value in [
                ("Next page", "Hello, Copilot!"),
                ("Next page", "Waiting"),
                ("Show signal", "Delivered"),
                ("Start over", "Ready"),
            ]:
                steps.append(
                    dict(
                        action="tap",
                        target=dict(role="button", text=text),
                        expect=dict(conditions=[dict(label=value, exact=True)], timeout_ms=6000),
                    )
                )
        shared = dict(
            package=dict(android="io.github.soloong.mirrorstory", ios=BUNDLE), steps=steps
        )
        if expected == "Ready":
            desktop("approve_matrix")
        run = mcp(
            "regression_start",
            dict(plan=shared, confirm=True, matrix=expected == "Ready", video=True),
        )
        for _ in range(100):
            result = cli("profile-report", run["run_id"])
            if result["state"] != "running":
                print("Portable replay", result)
                with zipfile.ZipFile(result["evidence_zip"]) as z:
                    check(
                        z.testzip() is None and z.getinfo("replay.mp4").file_size > 1000,
                        "Video bundle",
                    )
                shutil.copyfile(result["evidence_zip"], "build/" + expected + ".zip")
                if expected == "Ready":
                    check(
                        result["restored"]
                        and len(result["environments"]) == 2
                        and result["sent"] == 14,
                        "Matrix restored",
                    )
                return result
            time.sleep(0.3)
        raise RuntimeError("Portable replay timed out")

    runs = [portable_run("Ready"), portable_run("Unexpected")]
    summary = mcp("case_lab", dict(operation="evidence", reports=runs))
    check(summary["runs"][0]["outcome"] == "passed", "Portable replay")
    check(summary["first_difference"] == 3 and not summary["passed"], "Detected failed reset")
    Path("build/checkpoints.json").write_text(json.dumps(runs))
    for name, value in [
        ("simulate_location", "37.3,-122.0"),
        ("simulate_location", "clear"),
        ("simulate_notification", "Mirror fixture"),
    ]:
        # Only the newly created disposable simulator runs these checks.
        args = dict(package=BUNDLE, value=value, confirm=True)
        mcp(name, args, lite=True)
        desktop("approve_app", name=name, package=BUNDLE, value=value)
        check(mcp(name, args)["submitted"], name)
    desktop("revoke")
    cli("tap", "1", "1", denied=True)
    result = dict(runtime=runtime, health=cli("stream-health"), report=report, ocr=lines)
    Path("build/iphone.json").write_text(json.dumps(result, indent=2))
    desktop("disconnect")


def test_app_lifecycle():
    # New WDA session on iphone.sh's disposable simulator. Never reuse the
    # archive grant, device binding or approvals from the UI regression.
    connect()
    check(desktop("bind")["simulator"] == udid, "Check lifecycle simulator identity")
    secondary = BUNDLE + ".secondary"
    opts = dict(package=secondary, confirm=True)

    def installed():
        # A broken simulator must fail the test, never count as an uninstall.
        data = subprocess.check_output(["xcrun", "simctl", "listapps", udid], timeout=30)
        apps = plistlib.loads(
            subprocess.check_output(
                ["plutil", "-convert", "xml1", "-o", "-", "-"], input=data, timeout=10
            )
        )
        if BUNDLE not in apps:
            raise RuntimeError("Missing primary fixture")
        return secondary in apps

    def change_app(name):
        installing = name == "install_app"
        check(installed() != installing, f"{name} precondition")
        path = {"path": os.environ["MIRROR_TEMP_FIXTURE"]} if installing else {}
        desktop("approve_app", name=name, package=secondary, **path)
        try:
            result = mcp(name, opts)
        except AutomationRevoked:
            # SpringBoard can pause MJPEG during installation. The post-action
            # guard must still reject the RPC. Never repeat an ambiguous write.
            state = desktop("frame")
            check(
                state["mode"] == "watch" and not state["simulator_bound"] and not state["archive"],
                "Stream loss revoked privileges",
            )
            cli("tap", "1", "1", denied=True)
            check(installed() == installing, f"{name} committed before revocation")
            desktop("disconnect")
            connect()
            check(desktop("bind")["simulator"] == udid, "Recheck lifecycle identity")
        else:
            check(result["simulator"] == udid and installed() == installing, name)

    change_app("install_app")
    check(mcp("start_app", opts)["simulator"] == udid, "Launch secondary fixture")
    check(
        mcp("start_app", dict(package=BUNDLE, confirm=True))["simulator"] == udid,
        "Restore primary fixture",
    )
    check(cli("runtime", BUNDLE)["pid"] > 0, "Primary fixture in foreground")
    check(mcp("stop_app", opts)["simulator"] == udid, "Stop secondary fixture")
    change_app("uninstall_app")
    change_app("install_app")
    check(
        mcp("launch_link", dict(url="mirrorfixture://test", confirm=True))["simulator"] == udid,
        "Custom URL",
    )
    desktop("revoke")
    cli("tap", "1", "1", denied=True)
    desktop("disconnect")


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
        if os.environ.get("MIRROR_TEMP_FIXTURE"):
            test_app_lifecycle()
    except Exception:
        try:
            state = desktop("frame")
            print("Failure context", state["mode"], state["health"], flush=True)
        except Exception as error:
            print("Status unavailable", type(error).__name__)
        raise
    finally:
        process.stdin.close()
        process.wait(timeout=20)
