"""Host-side stream observations. Optional Time Profiler traces stay on this Mac."""

import html
import json
import os
import subprocess
import threading
import uuid
from time import monotonic

from device import xcode


def runtime(stream, package):
    start = monotonic()
    app = stream.driver.request("/wda/activeAppInfo")
    if app["bundleId"] != package:
        raise ValueError("Expected foreground app " + package)
    return dict(
        package=package,
        pid=int(app["pid"]),
        stream=stream.health(),
        wda_roundtrip_ms=round((monotonic() - start) * 1000, 1),
    )


def document(data):
    return (
        '<!doctype html><meta charset="utf-8"><title>Mirror Copilot</title><h1>Mirror Copilot for iOS</h1><pre>'
        + html.escape(json.dumps(data, ensure_ascii=False, indent=2))
        + "</pre>"
    )


class Profile:
    def __init__(self, a, folder):
        self.seconds = a.get("seconds", 15)
        self.interval = a.get("interval_s", 2)
        self.trace = a.get("trace_seconds", 0)
        self.archive = a.get("archive", False)
        if (
            not 2 <= self.seconds <= 120
            or not 1 <= self.interval <= 10
            or not 0 <= self.trace <= min(15, self.seconds)
        ):
            raise ValueError("Invalid duration")
        if self.trace and not self.archive:
            raise ValueError("Trace requires archive")
        self.stop = threading.Event()
        self.data = dict(package=a["package"], state="running", run_id=uuid.uuid4().hex, samples=[])
        self.folder = folder / self.data["run_id"]

    def execute(self, service, stream, epoch):
        proc = None
        start = monotonic()
        try:
            if self.archive:
                self.folder.mkdir(parents=True)
            while monotonic() - start < self.seconds:
                service.authorized(stream, epoch)
                if self.stop.is_set():
                    raise InterruptedError("Stopped")
                sample = runtime(stream, self.data["package"])
                service.authorized(stream, epoch)
                if self.data["samples"] and sample["pid"] != self.data["samples"][0]["pid"]:
                    raise RuntimeError("Process changed")
                if self.trace and proc is None:
                    if not xcode() or stream.driver.usb is None or sample["pid"] <= 0:
                        raise ValueError("Time Profiler requires Xcode and a USB target")
                    command = [
                        "/usr/bin/xcrun",
                        "xctrace",
                        "record",
                        "--template",
                        "Time Profiler",
                        "--device",
                        stream.driver.serial,
                        "--attach",
                        str(sample["pid"]),
                        "--time-limit",
                        str(self.trace) + "s",
                        "--output",
                        str(self.folder / "cpu.trace"),
                    ]
                    proc = subprocess.Popen(
                        command,
                        env=dict(os.environ, DEVELOPER_DIR=xcode()),
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        stdin=subprocess.DEVNULL,
                    )
                sample["elapsed_ms"] = round((monotonic() - start) * 1000)
                self.data["samples"].append(sample)
                delay = min(self.interval, max(0, self.seconds - (monotonic() - start)))
                if self.stop.wait(delay):
                    raise InterruptedError("Stopped")
            if proc:
                if proc.wait(timeout=30) or not (self.folder / "cpu.trace").exists():
                    raise RuntimeError("Time Profiler could not capture this process")
                self.data["trace"] = str(self.folder / "cpu.trace")
            service.authorized(stream, epoch)
            self.data["state"] = "completed"
        except InterruptedError:
            self.data["state"] = "stopped"
        except Exception as exc:
            self.data.update(state="failed", error=str(exc))
        finally:
            if proc and proc.poll() is None:
                proc.terminate()
            if self.archive and self.folder.exists():
                try:
                    (self.folder / "report.html").write_text(document(self.data))
                    (self.folder / "report.json").write_text(json.dumps(self.data))
                    self.data["directory"] = str(self.folder)
                except OSError as exc:
                    self.data.update(state="failed", error=str(exc))
