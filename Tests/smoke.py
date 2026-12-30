"""Run after bash build.sh. Uses only loopback and a generated test image."""

import base64
import json
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

subprocess.run(["swift", "Tests/fixture.swift"], check=True)
image = Path("build/test.png")


def run(*args):
    return subprocess.run(["build/ios-copilot", *args], capture_output=True, text=True, timeout=20)


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        assert self.path == "/screenshot"
        data = json.dumps({"value": base64.b64encode(image.read_bytes()).decode()}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)


with HTTPServer(("127.0.0.1", 8100), Fixture) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        local = json.loads(run("ocr", image).stdout)
        assert local[0]["text"] == "Mirror Copilot 2026"
        assert json.loads(run("capture").stdout) == local
    finally:
        server.shutdown()
assert run("ocr", "build/missing.png").returncode == 1
assert run("bad").returncode == 2
print("OK: file OCR, simulated WDA, missing image, invalid arguments")
