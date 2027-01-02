"""Exercise the shipped executables with an isolated home and a fake WDA."""

import base64
import json
import os
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

exe = Path("build/ios-copilot").resolve()
resources = exe.parents[1] / "Resources"
png = Path("build/test.png").read_bytes()
jpeg = subprocess.check_output([str(exe), "frame", "detail"], input=png)
jpg = base64.b64decode(json.loads(jpeg)["data"])
sent = []
session = None


class WDA(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, value):
        data = json.dumps(dict(value=value, sessionId=session)).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.end_headers()
            try:
                while True:
                    self.wfile.write(
                        b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(jpg)).encode()
                        + b"\r\n\r\n"
                        + jpg
                        + b"\r\n"
                    )
                    time.sleep(0.08)
            except OSError:
                pass
            return
        routes = {
            "/status": {},
            "/wda/activeAppInfo": {"bundleId": "example.demo", "pid": 71},
            "/window/size": dict(width=420, height=115),
            "/source": '<root><button label="OK" visible="true"/></root>',
            "/screenshot": base64.b64encode(png).decode(),
        }
        self.reply(routes[self.path])

    def do_POST(self):
        global session
        p = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/session":
            session = "session1"
            self.reply(dict(sessionId=session))
        else:
            assert self.path.startswith("/session/session1/wda/")
            sent.append((self.path.split("/")[-1], p))
            self.reply(None)

    def do_DELETE(self):
        global session
        session = None
        self.reply(None)


def admin(cmd, denied=False, **kwargs):
    proc.stdin.write(json.dumps(dict(cmd=cmd, **kwargs)) + "\n")
    proc.stdin.flush()
    reply = json.loads(proc.stdout.readline())
    assert ("error" in reply) == denied, reply
    return reply


def cli(*args, fail=False, stdin=None):
    p = subprocess.run(
        [str(exe), *args], env=env, input=stdin, text=True, capture_output=True, timeout=15
    )
    assert (p.returncode != 0) == fail, (args, p.stdout[:160], p.stderr[-600:])
    if not fail:
        return json.loads(p.stdout)


def mcp(method, params, lite=False):
    req = dict(jsonrpc="2.0", method=method, id=1, params=params)
    return cli("mcp", *(["--lite"] if lite else []), stdin=json.dumps(req) + "\n")["result"]


def check():
    admin("connect", serial="localhost")
    time.sleep(0.35)
    assert admin("frame")["image"]
    assert cli("status")["connected"]
    assert cli("stream-health")["source"] == "MJPEG"
    assert cli("ocr")["lines"][0]["text"] == "Mirror Copilot 2026"
    assert cli("find", "Copilot")["matches"]
    assert cli("ui-state", "--contains", "OK")["nodes"]
    cli("tap", "0", "0", fail=True)
    cli("call", "mirror_enable", fail=True)
    cli("--window", "unknown", "status", fail=True)
    assert not sent
    tools = mcp("tools/list", {})["tools"]
    lite = mcp("tools/list", {}, True)["tools"]
    assert len(tools) == 52 and len(lite) == 22
    with subprocess.Popen(
        [
            str(resources / "python/bin/python3"),
            "-B",
            str(resources / "Service/service.py"),
            "w01234567",
        ],
        env=env,
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as second:
        second.stdin.write('{"cmd":"connect","serial":"localhost"}\n')
        second.stdin.flush()
        assert "another window" in json.loads(second.stdout.readline())["error"]
        assert len(cli("windows")["windows"]) == 2
        assert not cli("--window", "w01234567", "status")["connected"]
        second.stdin.close()
    assert mcp("initialize", {"protocolVersion": "2025-06-18"})["protocolVersion"] == "2025-06-18"
    assert mcp("tools/call", {"name": "mirror_screenshot"})["content"][0]["type"] == "image"
    assert cli("status")["mode"] == "manual"
    tap = dict(name="tap", args=dict(x=10, y=10))
    admin("input", **tap)
    admin("input", name="swipe", args=dict(x=10, y=10, end_x=40, end_y=50))
    assert [route for route, _ in sent] == ["tap", "dragfromtoforduration"]
    cli("tap", "10", "10", fail=True)
    assert mcp("tools/call", dict(name="mirror_tap", arguments=tap["args"]))["isError"]
    admin("input", name="case_record_start", args=dict(package="example.demo"), denied=True)
    admin("revoke")
    assert cli("status")["mode"] == "watch"
    admin("input", **tap, denied=True)
    assert len(sent) == 2
    sent.clear()
    admin("enable")
    assert cli("status")["mode"] == "test"
    admin("input", **tap)
    assert len(sent) == 1
    sent.clear()
    admin("manual")
    cli("tap", "10", "10", fail=True)
    assert not sent
    admin("enable")
    assert mcp("tools/call", dict(name="mirror_tap", arguments=dict(x=3, y=4)), True)["isError"]
    assert not sent
    assert cli("runtime", "example.demo")["pid"] == 71
    cli("profile-start", "example.demo", "--archive", fail=True)
    admin("archive")
    profile = cli(
        "profile-start", "example.demo", "--seconds", "2", "--interval-s", "1", "--archive"
    )
    time.sleep(2.1)
    stats = cli("profile-report", profile["run_id"])
    assert (
        stats["state"] == "completed"
        and len(stats["samples"]) == 2
        and Path(stats["directory"], "report.html").exists()
    )
    cli("case-record-start", "example.demo")
    size = json.loads(jpeg)
    args = dict(x=size["width"] // 2, y=0)
    assert not mcp("tools/call", dict(name="mirror_tap", arguments=args))["isError"]
    assert sent[-1] == ("tap", dict(x=210, y=0))
    cli("swipe", "10", "20", "40", "50")
    cli("send-text", "private", fail=True)
    cli("tap", "65535", "0", fail=True)
    plan = cli("case-record-stop")["plan"]
    assert len(plan["steps"]) == 2 and sent[-1][0] == "dragfromtoforduration"
    cli("send-text", "Hello")
    assert sent[-1][0] == "keys"
    plan["steps"][0]["expect"] = {"conditions": [{"ui": "OK"}]}

    def start(rounds=1):
        return cli(
            "call",
            "mirror_regression_start",
            json.dumps(dict(plan=plan, rounds=rounds, confirm=True)),
        )["run_id"]

    rid = start()
    for _ in range(20):
        report = cli("profile-report", rid)
        if report["state"] != "running":
            break
        time.sleep(0.1)
    assert report["verdict"] == "passed", report
    rid = start(100)
    cli("tap", "1", "1", fail=True)
    admin("revoke")
    time.sleep(0.35)
    count = len(sent)
    cli("tap", "1", "1", fail=True)
    time.sleep(0.6)
    assert count == len(sent)
    admin("disconnect")
    assert not session
    print("PASS: 52 Full / 22 Lite, streaming, OCR, MCP/CLI, gestures, plan, assertions, revoke")


with (
    tempfile.TemporaryDirectory(dir="/tmp") as home,
    ThreadingHTTPServer(("127.0.0.1", 8100), WDA) as wda,
    ThreadingHTTPServer(("127.0.0.1", 9100), WDA) as video,
):
    env = dict(os.environ, HOME=home, IOS_READER=str(exe))
    for server in [wda, video]:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    proc = subprocess.Popen(
        [str(resources / "python/bin/python3"), "-B", str(resources / "Service/service.py")],
        env=env,
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        check()
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)
        video.shutdown()
        wda.shutdown()
