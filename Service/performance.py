"""Host-side stream observations. Optional Time Profiler traces stay on this Mac."""

import html
import json
import os
import subprocess
import threading
import uuid
from time import monotonic

from device import xcode
from simulator import process


def runtime(stream, package):
    start = monotonic()
    app = stream.driver.request("/wda/activeAppInfo")
    if app["bundleId"] != package:
        raise ValueError("Expected foreground app " + package)
    latency = round((monotonic() - start) * 1000, 1)
    return dict(
        package=package,
        pid=int(app["pid"]),
        stream=stream.health(),
        **process(stream, app),
        wda_roundtrip_ms=latency,
    )


def document(data):
    def safe(value):
        return html.escape(str(value))

    title = data.get("title") or data.get("package", "Mirror Copilot")
    verdict = data.get("verdict", data.get("state", ""))
    sections = [
        "<!doctype html><meta charset=utf-8><title>Mirror Copilot</title>",
        "<style>body{font:16px system-ui;margin:5% auto;max-width:960px;color:#1b2743;padding:20px}strong{color:#4347bf}td,th{padding:10px;border-bottom:1px solid #ddd;text-align:left}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6fa;padding:18px}</style>",
        "<strong>Mirror Copilot for iOS</strong>",
        f"<h1>{safe(title)}</h1><h2>{safe(verdict)}</h2>",
    ]
    for key in ("completed_rounds", "sent", "elapsed_ms", "version", "sample_count", "error"):
        if key in data:
            sections.append(f"<p>{key} &nbsp; <b>{safe(data[key])}</b></p>")
    if data.get("summary"):
        sections.append(
            "<table><tr><th>Metric</th><th>Mean</th><th>Peak</th><th>End − start</th></tr>"
        )
        for key, values in data["summary"].items():
            sections.append(
                "<tr><td>"
                + safe(key)
                + "</td>"
                + "".join(f"<td>{safe(values[k])}</td>" for k in ("mean", "peak", "delta"))
                + "</tr>"
            )
        sections.append("</table>")
    sections.append(
        "<p>Timing includes host and WDA work. Simulator RSS is in KiB. Stream FPS measures incoming frames.</p>"
    )
    sections.append(
        "<details open><summary>Evidence</summary><pre>"
        + safe(json.dumps(data, ensure_ascii=False, indent=2))
        + "</pre></details>"
    )
    return "".join(sections)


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
            samples = self.data["samples"]
            summary = {}
            for field in ("cpu_percent", "rss_kib", "wda_roundtrip_ms"):
                series = [s[field] for s in samples if field in s]
                if series:
                    summary[field] = dict(
                        peak=max(series),
                        mean=round(sum(series) / len(series), 2),
                        delta=series[-1] - series[0],
                    )
            self.data.update(summary=summary, state="completed")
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
