"""Portable viewer integration with a local WDA stub. No Mac SDK required."""
import base64
import json
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "portable"))
from desktop import Viewer, Remote


class FakeWDA(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, value):
        body = json.dumps(dict(value=value, sessionId=self.server.session)).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/status":
            self.reply(dict(ready=True))
        elif self.path == "/screenshot":
            self.reply(base64.b64encode(b"\xff\xd8test").decode())
        elif self.path == "/window/size":
            self.reply(dict(width=390, height=844))
        else:
            self.send_error(404)

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/session":
            self.server.session = "mine"
        else:
            self.server.sent.append((self.path, payload))
        self.reply({})

    def do_DELETE(self):
        if self.path == "/session/" + str(self.server.session):
            self.server.session = None
        self.reply({})


class PortableTests(unittest.TestCase):
    def test_endpoints(self):
        for host in ("0.0.0.0", "8.8.8.8", "169.254.169.254", "bad.host"):
            with self.assertRaises(ValueError):
                Remote(host, 8100, 9100)
        with self.assertRaises(ValueError):
            Remote("127.0.0.1", True, 9100)

    def test_control(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), FakeWDA) as server:
            server.session, server.sent = "other", []
            threading.Thread(target=server.serve_forever, daemon=True).start()
            viewer = Viewer()
            try:
                port = server.server_port
                session = viewer.command("connect",dict(host="127.0.0.1",port=port,video=port))
                for _ in range(100):
                    if viewer.driver.frame:
                        break
                    time.sleep(.02)
                self.assertEqual(viewer.driver.source, "Screenshot")
                with self.assertRaises(PermissionError):
                    viewer.command("tap",session)
                with self.assertRaises(RuntimeError):
                    viewer.command("manual",session)
                self.assertEqual(server.session,"other")
                server.session = None
                viewer.command("manual",session)
                point = dict(session,width=780,height=1688,x=390,y=844)
                viewer.command("tap",point)
                self.assertEqual(server.sent,[("/session/mine/wda/tap",dict(x=195,y=422))])
                viewer.command("watch",session)
                self.assertIsNone(server.session)
                viewer.command("manual",session)
                server.session = "other"
                with self.assertRaises(PermissionError):
                    viewer.command("tap",point)
                self.assertEqual(len(server.sent),1)
                viewer.command("disconnect",session)
                self.assertEqual(server.session,"other")
            finally:
                viewer.disconnect()
                server.shutdown()


if __name__ == "__main__":
    unittest.main()
