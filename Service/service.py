"""The GUI owns the process. Only its private stdin can change authorization."""

import run_extras
import base64
import socket
import struct
import simulator
import subprocess
import plistlib
import fcntl
import re
import json
import os
import socketserver
import sys
import threading
from pathlib import Path
from time import monotonic, sleep

from catalog import TOOLS, WRITES, validate
from device import Driver, devices, launch, teams, xcode
from observe import Stream, validate_step
from vision import analyze
from performance import Profile, document, runtime
from replay import Run, compare

ROOT = Path.home() / "Library/Application Support/iOSMirrorCopilot"
WINDOW = sys.argv[1] if __name__ == "__main__" and len(sys.argv) > 1 else "main"
SOCKET = str(ROOT / (WINDOW + ".sock"))


def record_button(stream, args):
    size = stream.read("size")
    window = stream.driver.request("/window/size")
    x, y = (args[k] * window[d] / size[d] for k, d in (("x", "width"), ("y", "height")))
    nodes = stream.elements()
    if len(nodes) >= 1000:
        return None
    buttons = []
    for node in nodes:
        if node.get("type") != "XCUIElementTypeButton" or node.get("enabled") != "true":
            continue
        box = [float(node[k]) for k in ("x", "y", "width", "height")]
        buttons.append(dict(box=box, id=node.get("name"), text=node.get("label")))
    return run_extras.button_at(buttons, x, y)


def windows():
    import socket

    result = []
    for path in sorted(ROOT.glob("*.sock")):
        if path.stem == WINDOW:
            result.append(service.status())
            continue
        if not re.fullmatch("main|w[0-9a-f]{8}", path.stem):
            continue
        try:
            with socket.socket(socket.AF_UNIX) as link:
                link.settimeout(0.3)
                link.connect(str(path))
                link.sendall(b'{"name":"status","args":{}}\n')
                result.append(json.loads(link.makefile("rb").readline(65536)))
        except (ValueError, OSError):
            continue
    return result


def background(fn, *args):
    threading.Thread(target=fn, args=args, daemon=True).start()


class Service:
    def __init__(self):
        self.push = False
        self.generation = 0
        self.target_fps = 10
        self.simulator = None
        self.approved = None
        self.video = None
        self.finished_video = None
        self.lease = None
        self.video_lock = threading.Lock()
        self.stream = None
        self.matrix_approval = None
        from speed_proxy import Speed
        self.speed = Speed(18890)
        self.epoch = 0
        self.manual = False
        self.expiry = 0
        self.archive = False
        self.recording = None
        self.run = None
        self.runner = None
        self.closing = False
        self.writer = threading.Lock()
        self.setup_status = ""
        self.preparing = False

    def revoke(self):
        self.matrix_approval = None
        self.epoch += 1
        self.simulator = None
        self.approved = None
        self.manual = False
        self.expiry = 0
        self.archive = False
        self.recording = None
        if self.run:
            self.run.stop.set()
            self.run = None
        simulator.stop_video(self)

    def disconnect(self):
        self.revoke()
        if self.stream:
            self.stream.closed = True
            self.stream.driver.close()
            self.stream = None
        if self.lease:
            self.lease.close()
            self.lease = None

    def connect(self, serial, generation=0):
        self.disconnect()
        self.generation = generation
        driver = Driver(serial)
        if not re.fullmatch("[A-Za-z0-9-]+", serial):
            raise ValueError("Invalid serial")
        lease = (ROOT / ("device-" + serial + ".lock")).open("a")
        try:
            fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lease.close()
            raise RuntimeError("Device in use by another window")
        driver.request("/status")
        self.lease = lease
        self.stream = Stream(driver)
        self.stream.generation = self.generation
        self.manual = True
        background(self.stream.run)

    def push_frames(self):
        # Desktop stdin is a private duplex socket. Commands flow in and binary
        # frames flow out. Neither OCR nor WDA input can block the video reader.
        with socket.fromfd(0, socket.AF_UNIX, socket.SOCK_STREAM) as channel:
            last = None
            while not self.closing:
                stream = self.stream
                if not stream or stream.closed:
                    sleep(0.025)
                    continue
                if not stream.updated.wait(0.25):
                    continue
                stream.updated.clear()
                frame = stream.frame
                if stream is not self.stream or frame is None:
                    continue
                seq, received, data = frame
                generation = stream.generation
                if last == (generation, seq):
                    continue
                last = (generation, seq)
                try:
                    channel.sendall(struct.pack(">IIId", generation, seq, len(data), received))
                    channel.sendall(data)
                except OSError:
                    return

    def enable_input(self, driver):
        driver.enable()
        if self.push and driver.requested_fps != self.target_fps:
            try:
                driver.set_fps(self.target_fps)
            except Exception:
                # Older WDA versions may not implement this setting.
                self.target_fps = driver.requested_fps

    def prepare(self, serial, team):
        try:
            folder = ROOT if WINDOW == "main" else ROOT / WINDOW
            folder.mkdir(exist_ok=True)
            self.runner = launch(serial, team, folder)
            for i in range(180):
                if self.closing:
                    self.runner.terminate()
                    return
                if self.runner.poll() is not None:
                    raise RuntimeError(
                        "签名或启动失败，请检查 Xcode 账号、设备信任与开发者模式，详见 setup.log"
                    )
                try:
                    Driver("localhost" if team == "sim" else serial).request("/status")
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
        if action == "boot":
            if req["udid"] not in [
                d["udid"] for d in simulator.available() if d["state"] == "Shutdown"
            ]:
                raise ValueError("Select a stopped simulator")
            return dict(result=simulator.simctl("boot", req["udid"]))
        if action == "bind":
            epoch = self.epoch
            self.authorized(self.stream, epoch)
            target = simulator.bind(self.stream)
            self.authorized(self.stream, epoch)
            self.simulator = target
            return dict(simulator=target)
        if action == "speed_start":
            stream, epoch = self.stream, self.epoch
            self.authorized(stream, epoch)
            def valid():
                return (self.epoch == epoch and self.stream is stream and not stream.closed
                        and not self.closing and self.expiry > monotonic())
            return self.speed.start(req["ip"], req["peer"], req, valid)
        if action == "approve_matrix":
            self.authorized(self.stream, self.epoch)
            if not self.simulator:
                raise PermissionError("Bind a simulator first")
            self.matrix_approval = (self.epoch, self.simulator, monotonic() + 60)
            return dict(approved=True)
        if action == "approve_app":
            epoch = self.epoch
            self.authorized(self.stream, epoch)
            if not self.simulator:
                raise PermissionError("Bind the simulator first")
            op = req["name"]
            package = req["package"]
            path = req.get("path", "")
            if op == "install_app":
                with (Path(path) / "Info.plist").open("rb") as f:
                    package = plistlib.load(f)["CFBundleIdentifier"]
            elif op in ("simulate_location", "simulate_notification"):
                path = simulator.scenario(op, req["value"])
            elif op != "uninstall_app":
                raise ValueError("Invalid request")
            self.authorized(self.stream, epoch)
            if package != req["package"]:
                raise ValueError("Unexpected package")
            self.approved = (op, package, path, epoch, monotonic() + 60)
            return dict(approved=op, package=package)
        if action == "history":
            if not self.stream:
                raise ValueError("Connect first")
            self.stream.history.toggle(req["enabled"] is True)
        elif action == "prepare":
            if self.preparing or self.runner and self.runner.poll() is None:
                raise RuntimeError("WDA 已运行或正在准备")
            self.setup_status = "正在准备签名和 WDA…"
            self.preparing = True
            background(self.prepare, req["serial"], req["team"])
        elif action == "connect":
            self.setup_status = ""
            self.connect(req["serial"], req.get("generation", 0) if self.push else 0)
        elif action == "disconnect":
            self.disconnect()
        elif action == "fps":
            if not self.push or req["fps"] not in (10, 20, 30):
                raise ValueError("Unsupported fps")
            if self.stream:
                if not self.manual:
                    self.authorized(self.stream, self.epoch)
                if not self.writer.acquire(False):
                    raise RuntimeError("Input busy")
                try:
                    driver = self.stream.driver
                    if not driver.session:
                        driver.enable()
                    driver.set_fps(req["fps"])
                finally:
                    self.writer.release()
            self.target_fps = req["fps"]
        elif action == "enable":
            stream = self.stream
            if not stream:
                raise RuntimeError("请先连接设备")
            stream.current()
            self.enable_input(stream.driver)
            # Session startup may briefly pause video. Still require a fresh frame.
            deadline = monotonic() + 5
            while not stream.closed and not self.status()["connected"] and monotonic() < deadline:
                sleep(0.1)
            stream.current()
            self.manual = False
            self.expiry = monotonic() + 900
        elif action == "manual":
            self.revoke()
            self.manual = self.stream is not None
        elif action == "input":
            # Only the desktop's private stdin can request a manual gesture.
            # Socket clients always enter call(), even if they supply extra fields.
            name = req["name"]
            if name not in ("tap", "swipe", "send_text"):
                raise ValueError("Unsupported desktop input")
            if not self.manual:
                return self.call(name, req["args"])
            return self.manual_input(name, validate(name, req["args"]))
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
        status.update(
            archive=self.archive, simulator_bound=bool(self.simulator), video=bool(self.video)
        )
        stream = self.stream
        if self.push:
            status.update(generation=self.generation, target_fps=self.target_fps)
        elif stream and status["connected"] and stream.count != req.get("last"):
            n, _, data = stream.current()
            status.update(seq=n, image=base64.b64encode(data).decode())
        return status

    def status(self):
        s = self.stream
        health = s.health() if s else {}
        live = bool(s and not s.closed and s.frame and health["age_ms"] <= 3000)
        active = live and self.expiry > monotonic()
        return dict(
            window_id=WINDOW,
            connected=live,
            serial=s.driver.serial if s else None,
            mode="test" if active else ("manual" if live and self.manual else "watch"),
            health=health,
            recording=self.recording is not None,
            history=bool(s and s.history.enabled),
        )

    def manual_input(self, name, args):
        stream, epoch = self.stream, self.epoch

        def guard():
            if not self.manual or not stream or self.stream is not stream or self.epoch != epoch:
                raise PermissionError("Desktop input disabled")
            stream.current()

        if not self.writer.acquire(False):
            raise RuntimeError("An input or regression is already running")
        try:
            guard()
            if not stream.driver.session:
                self.enable_input(stream.driver)
            self.gesture(stream, name, args, guard)
            return dict(sent=True)
        finally:
            self.writer.release()

    def authorized(self, stream, epoch):
        if self.stream is not stream or self.epoch != epoch or self.expiry <= monotonic():
            raise PermissionError("Enable Automation in the desktop app first")
        stream.current()

    def call(self, name, args):
        if args.get("window_id", WINDOW) != WINDOW:
            raise ValueError("Wrong window")
        args = validate(name, args)
        if name == "case_lab":
            from case_lab import review

            return review(args, "ios")
        if name == "sequence":
            args = dict(confirm=args.pop("confirm"), plan=args)
            name = "regression_start"
        status = self.status()
        if name == "windows":
            return dict(windows=windows())
        if name == "simulators":
            return dict(devices=simulator.available())
        if name == "devices":
            return dict(devices=list(devices()))
        if name == "capabilities":
            return dict(current=status, tools=[v["name"] for v in TOOLS.values()])
        if name == "diagnose":
            installed = bool(xcode())
            checks = {"xcode": installed, "wda": status["connected"]}
            advice = []
            if not installed:
                advice.append("Install Xcode and finish its first launch.")
            else:
                try:
                    checks["simulator"] = bool(simulator.available())
                    if not checks["simulator"]:
                        advice.append("Install an iOS runtime in Xcode Settings > Components.")
                except (ValueError, OSError, subprocess.SubprocessError):
                    checks["simulator"] = None
                    advice.append("Check CoreSimulator with xcrun simctl list devices.")
            if not status["connected"]:
                advice.append(
                    "Check WDA and MJPEG ports. For USB check device trust, Developer Mode and signing team."
                )
            return dict(
                current=status,
                xcode=installed,
                setup=self.setup_status,
                checks=checks,
                next_steps=advice,
            )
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
        if name in ("speed_set", "speed_status", "speed_release", "speed_stop"):
            return self.speed.call(name, args)
        if name == "runtime":
            snapshot = runtime(stream, args["package"])
            self.authorized(stream, epoch)
            return snapshot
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
                if run.video and (not self.simulator or not self.archive or self.video):
                    raise PermissionError(
                        "Bind simulator, authorize archive and stop other video first"
                    )
                if run.matrix:
                    token = self.matrix_approval
                    if not token or token[:2] != (epoch, self.simulator) or token[2] < monotonic():
                        raise PermissionError("Approve a single display matrix on desktop")
                    self.matrix_approval = None
                run.root = ROOT / "Reports"
                self.run = run
                background(run.execute, self, stream, epoch)
                retain = True
                return run.data.copy()
            return self.act(name, args, stream, epoch)
        finally:
            if not retain:
                self.writer.release()

    def observe(self, name, a, s, guard):
        if name == "timeline":
            return s.history.timeline(a)
        if name in ("observe", "response"):
            return s.history.sample(s, a, guard)
        if name in ("find_color", "find_image", "compare") or name == "ocr" and "region" in a:
            ref = s.history.reference(a) if name in ("find_image", "compare") else None
            return analyze(s.current(), name, a, ref)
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
            for step in a["steps"]:
                validate_step(step)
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
        s.history.record(name, a)
        return monotonic()

    def act(self, name, a, s, epoch):
        record = self.recording

        def guard():
            if record and name != "case_record_stop" and s.driver.foreground() != record["package"]:
                raise RuntimeError("Foreground changed")
            self.authorized(s, epoch)

        guard()
        if name in (
            "read_log",
            "crash_reports",
            "start_app",
            "stop_app",
            "launch_link",
            "simulate_location",
            "simulate_notification",
            "install_app",
            "uninstall_app",
            "video_start",
            "video_stop",
        ):
            if record:
                raise ValueError("Finish gesture recording first")
            result = simulator.perform(self, s, name, a, guard, ROOT / "Reports")
            guard()
            return result
        if name == "act_and_verify":
            action = a["action"].copy()
            op = action.pop("action", None)
            if op not in ("tap", "swipe", "click_text") or "verify_text" in action:
                raise ValueError("Expected a single gesture")
            action = validate(op, action)
            expect = a["expect"]
            visual = "conditions" not in expect
            if visual:
                if expect.get("mode", "change") not in ("change", "stable") or set(expect) - {
                    "mode",
                    "region",
                    "max_pixels",
                    "tolerance",
                    "timeout_ms",
                    "stable_ms",
                }:
                    raise ValueError("Expected change or stable")
                validate("observe", expect)
                if (
                    not 100 <= expect.get("timeout_ms", 3000) <= 15000
                    or not 50 <= expect.get("stable_ms", 400) <= 5000
                ):
                    raise ValueError("Invalid timing")
            else:
                validate_step(expect)
            with s.history.lock:
                s.history.pending += 1
            sent = False
            try:
                before = s.current()
                start = monotonic()
                self.act(op, action, s, epoch)
                sent = True
                guard()
                dispatched = s.driver.dispatch_time
                if visual:
                    check = s.history.sample(s, expect, guard, before, dispatched)
                else:
                    s.wait_after(monotonic(), guard)
                    check = s.check(expect, guard, since=dispatched)
                guard()
                return dict(
                    sent=True,
                    passed=check["matched"],
                    verification=check,
                    total_ms=round((monotonic() - start) * 1000),
                )
            except Exception as exc:
                return dict(sent=True if sent else None, passed=False, reason=str(exc))
            finally:
                s.history.finish()
        if name == "case_record_start":
            if record or s.driver.foreground() != a["package"]:
                raise ValueError("Already recording or foreground app differs")
            guard()
            self.semantic = a.get("semantic", False)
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
            a = dict(
                x=x + w // 2,
                y=y + h // 2,
                width=screen["width"],
                height=screen["height"],
            )
        target = None
        if record and self.semantic and name == "tap":
            target = record_button(s, a)
            guard()
        sent = self.gesture(s, name, a, guard)
        if record:
            if record["steps"]:
                record["steps"][-1]["delay_ms"] = min(10000, round(1000 * (sent - self.last)))
            self.last = sent
            step = dict(action=name, **a)
            record["steps"].append(run_extras.recorded(step, target) if self.semantic else step)
        result = dict(sent=True)
        if verify:
            try:
                s.wait_after(sent, guard, timeout=2)
                result["verified"] = s.check(
                    dict(conditions=[dict(ocr=verify)], timeout_ms=timeout), guard
                )["matched"]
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
        video = service.video
        if video and monotonic() >= video[2]:
            simulator.stop_video(service, expired=video)
        if service.expiry and (not service.status()["connected"] or monotonic() >= service.expiry):
            service.revoke()
        sleep(0.2)


if __name__ == "__main__":
    if not re.fullmatch("main|w[0-9a-f]{8}", WINDOW):
        raise ValueError("Invalid window")
    os.umask(0o077)
    ROOT.mkdir(parents=True, exist_ok=True)
    lock = (ROOT / (WINDOW + ".lock")).open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    Path(SOCKET).unlink(missing_ok=True)
    service = Service()
    if sys.argv[2:] == ["--push"]:
        service.push = True
        service.target_fps = 30
        background(service.push_frames)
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
        service.closing = True
        service.disconnect()
        if service.runner and service.runner.poll() is None:
            service.runner.terminate()
        Path(SOCKET).unlink(missing_ok=True)
