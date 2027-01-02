"""Portable viewer. WDA runs on a separate device or simulator host."""
import http.client
import ipaddress
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
service_root = ROOT if (ROOT / "Service/device.py").is_file() else ROOT.parent
sys.path.insert(0, str(service_root / "Service"))
from device import Driver


class Remote(Driver):
    def __init__(self, host, port, video):
        super().__init__("localhost")
        address = ipaddress.IPv4Address(host)
        networks = ("127.0.0.1/32", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
        if not any(address in ipaddress.ip_network(n) for n in networks):
            raise ValueError("Use localhost (127.0.0.1) or a trusted private IPv4 address")
        if any(type(p) is not int or not 1 <= p <= 65535 for p in (port, video)):
            raise ValueError("Invalid port")
        self.host, self.port, self.video = str(address), port, video
        self.stop = threading.Event()
        self.frame = None
        self.timestamp = 0
        self.delivered = None
        self.source = "Connecting"

    def connection(self, video=False):
        return http.client.HTTPConnection(self.host, self.video if video else self.port, timeout=5)

    def capture(self):
        try:
            for frame in self.frames():
                if self.stop.is_set():
                    return
                self.frame, self.timestamp, self.source = frame, time.monotonic(), "MJPEG"
        except (OSError, ValueError, http.client.HTTPException):
            pass
        while not self.stop.is_set():
            try:
                frame = self.screenshot()
                if not frame.startswith((b"\xff\xd8", b"\x89PNG")):
                    raise ValueError("Bad screenshot")
                self.frame, self.timestamp, self.source = frame, time.monotonic(), "Screenshot"
            except Exception:
                self.frame = None
                self.source = "Stream unavailable"
                return
            self.stop.wait(.25)

    def current(self):
        if self.stop.is_set() or not self.frame or time.monotonic() - self.timestamp > 3:
            raise ValueError("No fresh frame. Check WDA and reconnect.")


class Viewer:
    def __init__(self):
        self.lock = threading.Lock()
        self.driver = None
        self.key = None

    def disconnect(self):
        driver, self.driver, self.key = self.driver, None, None
        if driver:
            driver.stop.set()
            driver.close()

    def command(self, action, data):
        with self.lock:
            if action == "connect":
                if self.driver:
                    raise ValueError("Disconnect first")
                driver = Remote(data["host"], data["port"], data["video"])
                status = driver.request("/status")
                if "ios" not in status and "os" not in status and not status.get("ready"):
                    raise ValueError("Expected WebDriverAgent")
                self.driver, self.key = driver, secrets.token_hex(16)
                threading.Thread(target=driver.capture, daemon=True).start()
                return dict(key=self.key)
            driver = self.driver
            if not driver or data.get("key") != self.key:
                raise ValueError("Connection changed")
            if action == "disconnect":
                self.disconnect()
            elif action == "watch":
                driver.close()
            elif action == "manual":
                driver.current()
                driver.enable()
            elif action in ("tap", "swipe"):
                driver.current()
                if not driver.session:
                    raise PermissionError("Enable manual control first")
                names = ["width","height","x","y"]
                if action == "swipe":
                    names += ["end_x","end_y","duration_ms"]
                args = {key:data[key] for key in names}
                if any(type(v) is not int or not 0 <= v <= 32768 for v in args.values()):
                    raise ValueError("Invalid gesture")
                if min(args["width"],args["height"]) < 1 or args.get("duration_ms",0) > 3000:
                    raise ValueError("Invalid gesture")
                if driver.request("/status").get("sessionId") != driver.session:
                    driver.session = None
                    raise PermissionError("WDA session changed. Reconnect before manual input.")
                driver.send(action,args,driver.current)
            else:
                raise ValueError("Unknown action")
            return dict(ok=True)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self,*args):
        pass

    def reply(self, body, mime="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'; img-src blob:; style-src 'unsafe-inline'; script-src 'unsafe-inline'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/" or self.headers.get("Host") != self.server.authority:
            return self.send_error(404)
        self.reply((ROOT / "viewer.html").read_bytes(),"text/html; charset=utf-8")

    def do_POST(self):
        if (self.headers.get("Host") != self.server.authority or
                self.headers.get("Origin") != "http://" + self.server.authority or
                self.headers.get("X-Viewer") != self.server.token):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length","0"))
            if not 0 < size <= 4096:
                raise ValueError("Invalid request")
            data = json.loads(self.rfile.read(size))
            viewer = self.server.viewer
            if self.path == "/frame":
                driver = viewer.driver
                if not driver or data.get("key") != viewer.key:
                    raise ValueError("Connection changed")
                if not driver.frame and driver.source == "Connecting":
                    return self.reply(b"",status=204)
                driver.current()
                frame = driver.frame
                # A single desktop window polls here. Avoid re-sending each frame
                # while the stream or screenshot fallback waits for a new image.
                if driver.delivered is frame:
                    return self.reply(b"",status=204)
                driver.delivered = frame
                return self.reply(frame,"image/png" if frame.startswith(b"\x89PNG") else "image/jpeg")
            result = viewer.command(self.path[1:],data)
        except Exception as error:
            return self.reply(json.dumps(dict(error=str(error)[:180])).encode(),status=400)
        self.reply(json.dumps(result).encode())


def browser():
    for name in ("google-chrome","chromium","chromium-browser","microsoft-edge","msedge"):
        if shutil.which(name):
            return shutil.which(name)
    for key in ("PROGRAMFILES","PROGRAMFILES(X86)","LOCALAPPDATA"):
        if os.environ.get(key):
            for suffix in ("Google/Chrome/Application/chrome.exe","Microsoft/Edge/Application/msedge.exe"):
                path = Path(os.environ[key])/suffix
                if path.is_file():
                    return str(path)
    raise SystemExit("Install Chrome, Edge or Chromium to open Mirror Copilot.")


def main():
    exe = browser()
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        server.token = secrets.token_urlsafe(32)
        server.viewer = Viewer()
        server.authority = "127.0.0.1:" + str(server.server_port)
        url = "http://" + server.authority + "/#" + server.token
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            subprocess.run([exe,"--user-data-dir="+profile,"--no-first-run","--no-default-browser-check",
                            "--disable-background-mode","--app="+url],check=True)
        finally:
            server.shutdown()
            with server.viewer.lock:
                server.viewer.disconnect()


if __name__=="__main__":
    main()
