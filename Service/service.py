"""The GUI owns the process. Only its private stdin can change authorization."""

import base64
import json
import os
import socketserver
import sys
import threading
from pathlib import Path
from time import monotonic, sleep

from catalog import TOOLS, WRITES, validate
from device import Driver, devices, launch, teams, xcode
from observe import Stream
from performance import Profile, document, runtime
from replay import Run, compare

ROOT = Path.home() / "Library/Application Support/iOSMirrorCopilot"
SOCKET = str(ROOT / "main.sock")


def background(fn, *args):
    threading.Thread(target=fn, args=args, daemon=True).start()


class Service:
    def __init__(self):
        self.stream = None
        self.epoch = 0
        self.expiry = 0
        self.archive = False
        self.recording = None
        self.run = None
        self.runner = None
        self.writer = threading.Lock()
        self.setup_status = ""
        self.preparing = False

    def revoke(self):
        self.epoch += 1
        self.expiry = 0
        self.archive = False
        self.recording = None
        if self.run:
            self.run.stop.set()
            self.run = None

    def disconnect(self):
        self.revoke()
        if self.stream:
            self.stream.closed = True
            self.stream.driver.close()
            self.stream = None

    def connect(self, serial):
        self.disconnect()
        driver = Driver(serial)
        driver.request("/status")
        self.stream = Stream(driver)
        background(self.stream.run)

    def prepare(self, serial, team):
        try:
            self.runner = launch(serial, team, ROOT)
            for i in range(180):
                if self.runner.poll() is not None:
                    raise RuntimeError(
                        "签名或启动失败，请检查 Xcode 账号、设备信任与开发者模式，详见 setup.log"
                    )
                try:
                    Driver(serial).request("/status")
                    self.setup_status = "WDA 就绪，请点击连接"
                    return
                except Exception:
                    sleep(1)
            self.setup_status = "启动超时，请查看 setup.log"
        except Exception as exc:
            self.setup_status = str(exc)
        finally:
            self.preparing = False

    def admin(self, req):
        action = req["cmd"]
        if action == "scan":
            try:
                attached = list(devices())
            except OSError:
                attached = []
            return dict(devices=attached, teams=teams() if xcode() else [], xcode=bool(xcode()))
        if action == "prepare":
            if self.preparing or self.runner and self.runner.poll() is None:
                raise RuntimeError("WDA 已运行或正在准备")
            self.setup_status = "正在准备签名和 WDA…"
            self.preparing = True
            background(self.prepare, req["serial"], req["team"])
        elif action == "connect":
            self.setup_status = ""
            self.connect(req["serial"])
        elif action == "disconnect":
            self.disconnect()
        elif action == "enable":
            stream = self.stream
            if not stream:
                raise RuntimeError("请先连接设备")
            stream.current()
            stream.driver.enable()
            # Session startup may briefly pause video. Still require a fresh frame.
            deadline = monotonic() + 5
            while not stream.closed and not self.status()["connected"] and monotonic() < deadline:
                sleep(0.1)
            stream.current()
            self.expiry = monotonic() + 900
        elif action == "archive":
            self.authorized(self.stream, self.epoch)
            self.archive = True
        elif action == "revoke":
            self.revoke()
        elif action == "call":
            return self.call(req["name"], req.get("args", {}))
        elif action != "frame":
            raise ValueError("Unknown command")
        status = self.status()
        status["setup"] = self.setup_status
        stream = self.stream
        if stream and status["connected"] and stream.count != req.get("last"):
            n, _, data = stream.current()
            status.update(seq=n, image=base64.b64encode(data).decode())
        return status

    def status(self):
        s = self.stream
        health = s.health() if s else {}
        live = bool(s and not s.closed and s.frame and health["age_ms"] <= 3000)
        active = live and self.expiry > monotonic()
        return dict(
            window_id="main",
            connected=live,
            serial=s.driver.serial if s else None,
            mode="test" if active else "watch",
            health=health,
            recording=self.recording is not None,
        )

    def authorized(self, stream, epoch):
        if self.stream is not stream or self.epoch != epoch or self.expiry <= monotonic():
            raise PermissionError("Enable Automation in the desktop app first")
        stream.current()

    def call(self, name, args):
        args = validate(name, args)
        status = self.status()
        if name == "windows":
            return dict(windows=[status])
        if name == "devices":
            return dict(devices=list(devices()))
        if name == "capabilities":
            return dict(current=status, tools=[v["name"] for v in TOOLS.values()])
        if name == "diagnose":
            return dict(current=status, xcode=bool(xcode()), setup=self.setup_status)
        if name == "status":
            return status
        if name == "stream_health":
            return status["health"]
        stream, epoch = self.stream, self.epoch
        if not stream:
            raise ValueError("请先在桌面端连接 WDA")

        def guard():
            if stream is not self.stream:
                raise RuntimeError("Device changed")
            stream.current()

        guard()
        if name not in WRITES:
            result = self.observe(name, args, stream, guard)
            guard()
            return result
        self.authorized(stream, epoch)
        if name == "runtime":
            return runtime(stream, args["package"])
        if name in ("profile_status", "profile_stop", "profile_report"):
            run = self.run
            if not run or args["run_id"] != run.data["run_id"]:
                raise ValueError("Unknown run")
            if name == "profile_stop":
                run.stop.set()
            if args.get("format") == "html":
                return dict(html=document(run.data))
            return run.data.copy()
        if not self.writer.acquire(False):
            raise RuntimeError("An input or regression is already running")
        retain = False
        try:
            if (
                name in ("profile_start", "regression_start", "case_record_start")
                and self.run
                and self.run.data["state"] == "running"
            ):
                raise RuntimeError("Another run is active")
            if name == "profile_start":
                if self.recording or (args.get("archive") and not self.archive):
                    raise PermissionError("Stop recording and authorize archival on the desktop")
                profile = Profile(args, ROOT / "Reports")
                self.authorized(stream, epoch)
                self.run = profile
                background(profile.execute, self, stream, epoch)
                return profile.data.copy()
            if name == "regression_start":
                if self.recording:
                    raise ValueError("Stop recording first")
                run = Run(args, stream)
                self.authorized(stream, epoch)
                self.run = run
                background(run.execute, self, stream, epoch)
                retain = True
                return run.data.copy()
            return self.act(name, args, stream, epoch)
        finally:
            if not retain:
                self.writer.release()

    def observe(self, name, a, s, guard):
        if name == "screenshot":
            if a.get("mode", "preview") not in ("preview", "detail", "png"):
                raise ValueError("Invalid mode")
            return s.read(a.get("mode", "preview"))
        if name == "ocr":
            return s.read()
        if name == "inspect":
            return dict(ocr=s.read(), stream=s.health())
        if name == "ui_state":
            return dict(nodes=s.elements(a.get("contains", "")))
        if name == "find_text":
            return dict(
                matches=[
                    r
                    for r in s.read()["lines"]
                    if (a["text"] == r["text"] if a.get("exact") else a["text"] in r["text"])
                ]
            )
        if name == "wait_text":
            a = dict(
                conditions=[dict(ocr=a["text"], exact=a.get("exact", False))],
                timeout_ms=a.get("timeout_ms", 3000),
            )
        if name in ("wait_visual", "wait_text"):
            return s.check(a, guard)
        if name == "run_case":
            if (
                not 1 <= len(a["steps"]) <= 30
                or sum(t.get("timeout_ms", 3000) for t in a["steps"]) > 30000
            ):
                raise ValueError("Expected 1–30 steps, 30 seconds maximum")
            results = []
            for step in a["steps"]:
                result = s.check(step, guard)
                results.append(result)
                if not result["matched"]:
                    break
            return dict(passed=results[-1]["matched"], steps=results)
        if name == "regression_compare":
            return compare(a["baselines"])
        raise ValueError("Unknown read command")

    def gesture(self, s, name, a, guard):
        if name != "send_text":
            screen = s.read("size")
            for key in ["width", "height"]:
                if a.setdefault(key, screen[key]) != screen[key]:
                    raise ValueError("Use current full frame dimensions")
        s.driver.send(name, a, guard)
        return monotonic()

    def act(self, name, a, s, epoch):
        record = self.recording

        def guard():
            if record and name != "case_record_stop" and s.driver.foreground() != record["package"]:
                raise RuntimeError("Foreground changed")
            self.authorized(s, epoch)

        guard()
        if name == "case_record_start":
            if record or s.driver.foreground() != a["package"]:
                raise ValueError("Already recording or foreground app differs")
            guard()
            self.recording = dict(package=a["package"], title=a["package"], steps=[])
            return dict(recording=True, package=a["package"])
        if name == "case_record_stop":
            if not record:
                raise ValueError("Not recording")
            self.recording = None
            return dict(recording=False, plan=record)
        if record and (name == "send_text" or len(record["steps"]) >= 100):
            raise ValueError("Stop recording before sending text or exceeding 100 steps")
        verify = a.get("verify_text")
        if not 100 <= a.get("timeout_ms", 3000) <= 15000:
            raise ValueError("Invalid timeout")
        timeout = a.get("timeout_ms", 3000)
        if name == "click_text":
            screen = s.read()
            matches = [r for r in screen["lines"] if r["text"] == a["text"]]
            if len(matches) != 1 or matches[0]["confidence"] < 0.8:
                raise ValueError("Expected one confident exact match")
            x, y, w, h = matches[0]["box"]
            name = "tap"
            a = dict(x=x + w // 2, y=y + h // 2, width=screen["width"], height=screen["height"])
        sent = self.gesture(s, name, a, guard)
        if record:
            if record["steps"]:
                record["steps"][-1]["delay_ms"] = min(10000, round(1000 * (sent - self.last)))
            self.last = sent
            record["steps"].append(dict(action=name, **a))
        result = dict(sent=True)
        if verify:
            try:
                while s.current()[1] <= sent and monotonic() - sent < 2:
                    sleep(0.05)
                result["verified"] = (
                    s.current()[1] > sent
                    and s.check(dict(conditions=[dict(ocr=verify)], timeout_ms=timeout), guard)[
                        "matched"
                    ]
                )
            except Exception:
                result["verified"] = False
        return result


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(40)
        try:
            data = json.loads(self.rfile.readline(1024 * 1024))
            reply = service.call(data["name"], data["args"])
        except Exception as exc:
            reply = {"error": str(exc)}
        self.wfile.write(json.dumps(reply).encode() + b"\n")


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


def monitor():
    while True:
        if service.expiry and (not service.status()["connected"] or monotonic() >= service.expiry):
            service.revoke()
        sleep(0.2)


if __name__ == "__main__":
    import fcntl

    os.umask(0o077)
    ROOT.mkdir(parents=True, exist_ok=True)
    lock = (ROOT / "main.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    Path(SOCKET).unlink(missing_ok=True)
    service = Service()
    server = Server(SOCKET, Handler)
    background(server.serve_forever)
    background(monitor)
    try:
        for line in sys.stdin:
            try:
                answer = service.admin(json.loads(line))
            except Exception as exc:
                answer = dict(error=str(exc))
            print(json.dumps(answer, ensure_ascii=False), flush=True)
    finally:
        service.disconnect()
        if service.runner and service.runner.poll() is None:
            service.runner.terminate()
        Path(SOCKET).unlink(missing_ok=True)
