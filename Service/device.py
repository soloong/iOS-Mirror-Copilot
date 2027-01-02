"""USB via the system mux. No persistent tunnels or global developer settings."""

import base64
import http.client
import json
import os
import plistlib
import re
import socket
import struct
import subprocess
from pathlib import Path


def exact(stream, size):
    data = bytearray()
    while len(data) < size:
        chunk = stream.recv(size - len(data))
        if not chunk:
            raise ConnectionError("USB disconnected")
        data.extend(chunk)
    return bytes(data)


def mux(message, **args):
    stream = socket.socket(socket.AF_UNIX)
    stream.settimeout(5)
    try:
        stream.connect("/var/run/usbmuxd")
        body = plistlib.dumps(dict(MessageType=message, ProgName="iOSMirrorCopilot", **args))
        stream.sendall(struct.pack("<IIII", len(body) + 16, 1, 8, 1) + body)
        size, version, kind, tag = struct.unpack("<IIII", exact(stream, 16))
        if not 16 < size < 1048576 or (version, kind, tag) != (1, 8, 1):
            raise ValueError("Invalid USB response")
        reply = plistlib.loads(exact(stream, size - 16))
        if reply.get("Number"):
            raise ConnectionError("USB 已连接，请解锁、信任电脑并启动 WDA")
        return stream, reply
    except Exception:
        stream.close()
        raise


def devices():
    sock, info = mux("ListDevices")
    sock.close()
    return {
        item["Properties"]["SerialNumber"]: item["DeviceID"]
        for item in info["DeviceList"]
        if item["Properties"]["ConnectionType"] == "USB"
    }


class Connection(http.client.HTTPConnection):
    def __init__(self, usb, port=8100):
        if usb is None:
            port += int(os.environ.get("MIRROR_TEST_PORT_OFFSET", "0"))
        super().__init__("127.0.0.1", port, timeout=6)
        self.usb = usb

    def connect(self):
        if self.usb is None:
            return super().connect()
        self.sock, _ = mux("Connect", DeviceID=self.usb, PortNumber=socket.htons(self.port))
        self.sock.settimeout(self.timeout)


class Driver:
    def __init__(self, serial):
        self.serial = serial
        self.usb = None if serial == "localhost" else devices()[serial]
        self.session = None
        self.simulator_taps = False
        self.original_fps = None
        self.requested_fps = 10

    def connection(self, video=False):
        return Connection(self.usb, 9100 if video else 8100)

    def request(self, path, body=None, method=None):
        link = self.connection()
        # XCTest may initialize accessibility and the keyboard on the first session.
        # Never retry a POST after a timeout, especially a gesture.
        if path == "/session":
            link.timeout = 35
        elif body is not None and path.startswith("/session/"):
            # XCTest can wait for UI idleness both before and after a gesture.
            link.timeout = 25
        try:
            link.request(
                method or ("GET" if body is None else "POST"),
                path,
                None if body is None else json.dumps(body),
                {"Content-Type": "application/json"},
            )
            response = link.getresponse()
            if response.status != 200:
                raise RuntimeError(f"WDA {path.split('/')[-1]} HTTP {response.status}")
            result = json.loads(response.read(24 * 1024 * 1024))
            value = result["value"]
            if path == "/status":
                value["sessionId"] = result.get("sessionId")
            if isinstance(value, dict) and value.get("error"):
                raise RuntimeError(str(value["error"]))
            if path == "/session":
                self.session = result.get("sessionId") or value.get("sessionId")
            return value
        except TimeoutError as exc:
            raise TimeoutError(
                f"WDA {path.split('/')[-1]} timed out after {link.timeout}s"
            ) from exc
        finally:
            link.close()

    def set_fps(self, fps):
        # Only update the session created by this driver. Leave image quality and size alone.
        if not self.session or fps not in (10, 20, 30):
            raise ValueError("Expected an active session and 10, 20 or 30 fps")
        path = "/session/" + self.session + "/appium/settings"
        if self.original_fps is None:
            self.original_fps = int(self.request(path)["mjpegServerFramerate"])
        self.request(path, {"settings": {"mjpegServerFramerate": fps}})
        self.requested_fps = fps

    def close(self):
        if self.session:
            if self.original_fps is not None:
                try:
                    self.request(
                        "/session/" + self.session + "/appium/settings",
                        {"settings": {"mjpegServerFramerate": self.original_fps}},
                    )
                except Exception:
                    pass
            try:
                self.request("/session/" + self.session, method="DELETE")
            except Exception:
                pass
            self.session = None

    def enable(self):
        # Do not attach to an existing automation session or replace it.
        status = self.request("/status")
        if self.session != status.get("sessionId"):
            self.session = None
            self.original_fps = None
            self.requested_fps = 10
        creating = not self.session
        if creating:
            if status.get("sessionId"):
                raise RuntimeError("WDA session is in use")
            self.request("/session", {"capabilities": {"alwaysMatch": {}}})
        if not re.fullmatch("[a-zA-Z0-9-]+", self.session or ""):
            raise RuntimeError("Missing WDA session")

        if creating:
            self.simulator_taps = self.usb is None and bool(
                (status.get("ios") or {}).get("simulatorVersion")
            )

    def frames(self):
        link = self.connection(video=True)
        try:
            link.request("GET", "/")
            stream = link.getresponse()
            if stream.status != 200 or "multipart/" not in stream.getheader("Content-Type", ""):
                raise ValueError("No MJPEG")
            while True:
                line = stream.readline(512)
                if not line:
                    raise ConnectionError("MJPEG ended")
                if not line.startswith(b"--"):
                    continue
                headers = http.client.parse_headers(stream)
                count = int(headers.get("Content-Length", 0))
                if not 0 < count <= 16000000:
                    raise ValueError("Invalid frame length")
                frame = stream.read(count)
                if len(frame) != count or not frame.startswith(b"\xff\xd8"):
                    raise ValueError("Bad MJPEG")
                yield frame
        finally:
            link.close()

    def screenshot(self):
        return base64.b64decode(self.request("/screenshot"), validate=True)

    def foreground(self):
        return self.request("/wda/activeAppInfo")["bundleId"]

    def send(self, action, args, guard):
        if action == "send_text":
            route, payload = "keys", {"value": list(args["text"])}
        else:
            size = self.request("/window/size")
            w, h = args["width"], args["height"]
            if abs(w / h - size["width"] / size["height"]) > 0.015:
                raise ValueError("Orientation changed")

            def point(prefix):
                x, y = args[prefix + "x"], args[prefix + "y"]
                if not (0 <= x < w and 0 <= y < h):
                    raise ValueError("Coordinates outside frame")
                return {"x": x * size["width"] / w, "y": y * size["height"] / h}

            payload = point("")
            duration = args.get("duration_ms", 0) / 1000
            route = "tap"
            if action == "swipe":
                end = point("end_")
                route = "dragfromtoforduration"
                payload = dict(
                    fromX=payload["x"],
                    fromY=payload["y"],
                    toX=end["x"],
                    toY=end["y"],
                    duration=duration or 0.35,
                )
            elif duration:
                route = "touchAndHold"
                payload["duration"] = duration
        guard()
        from time import monotonic

        self.dispatch_time = monotonic()
        path = "/session/" + self.session
        if route == "tap" and self.simulator_taps:
            # WDA synthesizes an XCTest touch directly, without XCUIElement.tap's
            # settling delay. Keep fractional viewport points until synthesis.
            events = [
                dict(type="pointerMove", origin="viewport", duration=0, **payload),
                dict(type="pointerDown", button=0),
                dict(type="pause", duration=8),
                dict(type="pointerUp", button=0),
            ]
            finger = dict(
                type="pointer", id="finger", parameters={"pointerType": "touch"}, actions=events
            )
            try:
                self.request(path + "/actions", {"actions": [finger]})
            except Exception:
                # Never repeat an uncertain gesture. Use classic taps from the next input.
                self.simulator_taps = False
                raise
        else:
            self.request(path + "/wda/" + route, payload)


def xcode():
    candidates = [
        os.environ.get("DEVELOPER_DIR", ""),
        "/Applications/Xcode.app/Contents/Developer",
    ]
    candidates.extend(str(p) for p in Path("/Applications").glob("Xcode*.app/Contents/Developer"))
    return next((p for p in candidates if p and (Path(p) / "usr/bin/xcodebuild").exists()), None)


def teams():
    # Certificate common names can end in a personal ID. Use the team's OU.
    pem = subprocess.run(
        [
            "/usr/bin/security",
            "find-certificate",
            "-a",
            "-c",
            "Apple Development",
            "-p",
        ],
        capture_output=True,
        timeout=5,
    ).stdout
    ids = set()
    for cert in re.findall(b"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", pem, re.S):
        result = subprocess.run(
            [
                "/usr/bin/openssl",
                "x509",
                "-noout",
                "-subject",
                "-nameopt",
                "RFC2253",
                "-checkend",
                "0",
            ],
            input=cert,
            capture_output=True,
            timeout=3,
        )
        if result.returncode == 0:
            ids.update(re.findall(r"OU=([A-Z0-9]{10})\b", result.stdout.decode()))
    return sorted(ids)


def launch(serial, team, folder):
    if not xcode():
        raise ValueError("请安装完整 Xcode 并首次打开，登录 Apple 账号。已有 WDA 可直接连接。")
    if team == "sim":
        from simulator import available

        if serial not in [d["udid"] for d in available() if d["state"] == "Booted"]:
            raise ValueError("Select a booted iOS simulator")
        for port in (8100, 9100):
            with socket.socket() as check:
                check.bind(("127.0.0.1", port))
    elif not re.fullmatch("[A-Fa-f0-9-]{12,50}", serial) or serial not in devices():
        raise ValueError("请选择已信任的 USB 真机")
    if team != "sim" and not re.fullmatch("[A-Z0-9]{10}", team):
        raise ValueError("请在 Xcode 的 Accounts 中添加 Apple 账号，选择开发团队或填写 Team ID")
    import hashlib
    import tarfile

    archive = Path(__file__).with_name("wda.tgz")
    digest = (
        "vzbyaB2DucdhfSp/kaZYnO5K7JhyUIv7SMqc7nTe1vKzpR/ExPrkZ2erW6t0NVW1/TM8bajo3SjEFolqooJB3Q=="
    )
    if base64.b64encode(hashlib.sha512(archive.read_bytes()).digest()).decode() != digest:
        raise ValueError("WDA archive failed verification")
    source = folder / "wda-17.8.0"
    with tarfile.open(archive) as tar:
        tar.extractall(source, filter="data")
    project = source / "package/WebDriverAgent.xcodeproj"
    config = project / "project.pbxproj"
    original = config.read_text()
    config.write_text(
        original.replace(
            "com.facebook.WebDriverAgentRunner;",
            f"io.github.soloong.wda.{team.lower()};",
        )
    )
    args = [
        "/usr/bin/xcodebuild",
        "-project",
        str(project),
        "-scheme",
        "WebDriverAgentRunner",
        "-destination",
        "id=" + serial,
        "-derivedDataPath",
        str(folder / "DerivedData"),
        "-allowProvisioningUpdates",
        "-allowProvisioningDeviceRegistration",
        "DEVELOPMENT_TEAM=" + team,
        "CODE_SIGN_STYLE=Automatic",
        "USE_IP=127.0.0.1",
        "USE_PORT=8100",
        "MJPEG_SERVER_PORT=9100",
        "test",
    ]
    if team == "sim":
        args[args.index("-allowProvisioningUpdates") : args.index("USE_IP=127.0.0.1")] = [
            "-parallel-testing-enabled",
            "NO",
            "GCC_TREAT_WARNINGS_AS_ERRORS=NO",
        ]
    with (folder / "setup.log").open("w") as log:
        return subprocess.Popen(
            args,
            env=dict(os.environ, DEVELOPER_DIR=xcode()),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
