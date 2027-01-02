"""Only target a simulator proven to own WDA's foreground app process."""

import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import uuid
from time import monotonic
from urllib.parse import urlsplit

from device import xcode


def command(*args):
    if not xcode():
        raise ValueError("Full Xcode required")
    return ["/usr/bin/xcrun", "simctl", *args]


def simctl(*args):
    p = subprocess.run(
        command(*args),
        env=dict(os.environ, DEVELOPER_DIR=xcode()),
        capture_output=True,
        timeout=20,
    )
    if p.returncode:
        raise ValueError(p.stderr.decode(errors="replace")[:300])
    return p.stdout.decode(errors="replace")


def available():
    devices = json.loads(simctl("list", "devices", "available", "-j"))["devices"]
    return [
        dict(name=d["name"], udid=d["udid"], state=d["state"], runtime=k.split(".")[-1])
        for k, items in devices.items()
        if ".iOS-" in k
        for d in items
    ]


def process(stream, app):
    if stream.driver.usb is not None or int(app["pid"]) <= 0:
        return {}
    line = subprocess.run(
        ["/bin/ps", "-ww", "-p", str(int(app["pid"])), "-o", "%cpu=,rss=,comm="],
        text=True,
        capture_output=True,
        timeout=3,
    ).stdout.strip()
    match = re.fullmatch(
        r"([0-9.]+)\s+(\d+)\s+(.*/CoreSimulator/Devices/([0-9A-F-]{36})/data/.+\.app/([^/]+))",
        line,
    )
    if not match:
        return {}
    cpu, rss, path, udid, exe = match.groups()
    import plistlib

    with (Path(path).parent / "Info.plist").open("rb") as f:
        info = plistlib.load(f)
    if info["CFBundleIdentifier"] != app["bundleId"] or info["CFBundleExecutable"] != exe:
        return {}
    return dict(
        simulator=udid,
        cpu_percent=float(cpu),
        rss_kib=int(rss),
        executable=exe,
        version=info.get("CFBundleShortVersionString"),
    )


def bind(stream):
    app = stream.driver.request("/wda/activeAppInfo")
    target = process(stream, app).get("simulator")
    if not target:
        raise ValueError("Open a user-installed simulator app to identify this device")
    return target


def perform(service, stream, name, args, guard, root):
    if name == "video_stop":
        return stop_video(service)
    target = service.simulator
    if not target:
        raise PermissionError("Approve simulator access in this window first")
    package = args.get("package", "")
    if package and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{1,180}", package):
        raise ValueError("Invalid bundle ID")
    if name in ("read_log", "crash_reports", "video_start") and not service.archive:
        raise PermissionError("Desktop archive approval required")
    guard()
    if name == "video_start":
        if service.video or not 1 <= args.get("seconds", 15) <= 120:
            raise ValueError("Video busy or invalid duration")
        root.mkdir(exist_ok=True, parents=True)
        file = root / (uuid.uuid4().hex + ".mp4")
        proc = subprocess.Popen(
            command("io", target, "recordVideo", "--codec=h264", str(file)),
            env=dict(os.environ, DEVELOPER_DIR=xcode()),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        # Register immediately so revocation and the requested time limit also cover startup.
        with service.video_lock:
            try:
                guard()
            except Exception:
                proc.terminate()
                proc.communicate()
                raise
            service.finished_video = None
            service.video = (proc, file, monotonic() + args.get("seconds", 15))
        try:
            wait_for_recording(proc, guard)
            guard()
            if not service.video or proc.poll() is not None:
                raise RuntimeError("Recording stopped before the first frame")
        except Exception:
            stop_video(service)
            raise
        return dict(started=True, file=str(file))
    if name in ("read_log", "crash_reports"):
        app = stream.driver.request("/wda/activeAppInfo")
        detail = process(stream, app)
        if detail.get("simulator") != target or app["bundleId"] != package:
            raise ValueError("Foreground mismatch")
        pid = int(app["pid"])
        if name == "read_log":
            guard()
            data = simctl(
                "spawn",
                target,
                "log",
                "show",
                "--last",
                "10s",
                "--style",
                "compact",
                "--predicate",
                f"processIdentifier == {pid}",
            )
            return dict(pid=pid, lines=data[-24000:].splitlines()[-120:])
        reports = []
        for file in sorted(
            (Path.home() / "Library/Logs/DiagnosticReports").glob("*.ips"), reverse=True
        )[:300]:
            if (
                not file.name.startswith(detail["executable"] + "-")
                or file.stat().st_size > 5000000
            ):
                continue
            try:
                header, body = file.read_text().split("\n", 1)
                data = json.loads(body)
                if json.loads(header).get("bundleID") == package and target in data.get(
                    "procPath", ""
                ):
                    reports.append(
                        {
                            k: data.get(k)
                            for k in (
                                "captureTime",
                                "exception",
                                "termination",
                                "faultingThread",
                            )
                        }
                    )
            except (ValueError, OSError):
                continue
            if len(reports) == 10:
                break
        return dict(reports=reports)
    if not args.get("confirm"):
        raise ValueError("Explicit confirm required")
    if name in ("simulate_location", "simulate_notification"):
        value = scenario(name, args["value"])
        approval = service.approved
        if (
            not approval
            or approval[:4] != (name, package, value, service.epoch)
            or approval[4] < monotonic()
        ):
            raise PermissionError("Approve the exact simulator scenario on desktop first")
        if stream.driver.foreground() != package or bind(stream) != target:
            raise PermissionError("Foreground or simulator changed")
        guard()
        service.approved = None
        if name == "simulate_location":
            params = ("clear",) if value == "clear" else ("set", value)
            simctl("location", target, *params)
        else:
            import tempfile

            with tempfile.NamedTemporaryFile(suffix=".apns", mode="w") as payload:
                json.dump({"aps": {"alert": value}}, payload)
                payload.flush()
                simctl("push", target, package, payload.name)
        return dict(simulator=target, submitted=True)
    if name == "launch_link":
        url = args["url"]
        if (
            not urlsplit(url).scheme
            or urlsplit(url).scheme in ("file", "data", "javascript")
            or any(c.isspace() for c in url)
        ):
            raise ValueError("Invalid application link")
        cmd = ["openurl", target, url]
    elif name in ("start_app", "stop_app"):
        cmd = ["launch" if name == "start_app" else "terminate", target, package]
    elif name in ("install_app", "uninstall_app"):
        approval = service.approved
        if (
            not approval
            or approval[:2] != (name, package)
            or approval[3] != service.epoch
            or approval[4] < monotonic()
        ):
            raise PermissionError("Approve this operation and app on desktop first")
        path = approval[2]
        service.approved = None
        cmd = ["install", target, path] if name == "install_app" else ["uninstall", target, package]
    else:
        raise ValueError("Unsupported action")
    guard()
    return dict(result=simctl(*cmd)[:300], simulator=target)


def wait_for_recording(proc, guard):
    # simctl emits this marker on stderr after processing the first video frame.
    deadline = monotonic() + 15
    output = b""
    while monotonic() < deadline:
        guard()
        if not select.select([proc.stderr], [], [], 0.15)[0]:
            continue
        chunk = os.read(proc.stderr.fileno(), 4096)
        if not chunk:
            break
        output = (output + chunk)[-8192:]
        if b"Recording started" in output:
            return
    raise RuntimeError("No first video frame: " + output.decode(errors="replace")[-300:])


def stop_video(service, expired=None):
    # Finalize once. A timer for an older recording must never stop a newer one.
    with service.video_lock:
        video = service.video
        if expired is not None and expired is not video:
            return dict(stopped=False)
        if not video:
            result = service.finished_video
            service.finished_video = None
            return result or dict(stopped=False)
        service.video = None
        result = finalize_video(*video[:2])
        if expired is not None and service.archive:
            service.finished_video = result
        return result


def finalize_video(proc, file):
    if proc.poll() is None:
        proc.send_signal(signal.SIGINT)
    try:
        _, errors = proc.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        return dict(stopped=True, file=str(file), bytes=0, reason="Video finalization timed out")
    size = file.stat().st_size if file.exists() else 0
    if not size or proc.returncode:
        return dict(
            stopped=True, file=str(file), bytes=0, reason=errors.decode(errors="replace")[-300:]
        )
    return dict(stopped=True, file=str(file), bytes=size)


def scenario(name, value):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 160
        or not value.isprintable()
    ):
        raise ValueError("Invalid scenario value")
    if name == "simulate_location" and value != "clear":
        if not re.fullmatch(r"-?[0-9]{1,3}(?:\.[0-9]+)?,-?[0-9]{1,3}(?:\.[0-9]+)?", value):
            raise ValueError("Expected lat,lon or clear")
        lat, lon = map(float, value.split(","))
        if abs(lat) > 90 or abs(lon) > 180:
            raise ValueError("Location outside valid range")
    return value
