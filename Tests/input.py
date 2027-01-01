"""Coordinate and dispatch checks with no device access."""

import sys
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Service"))
from service import Service
from simulator import stop_video
from device import Driver
from observe import Stream


class InputTests(TestCase):
    def setUp(self):
        self.driver = Driver("localhost")
        self.driver.session = "ours"
        self.driver.simulator_taps = True
        self.size = dict(width=390, height=844)
        self.point = dict(width=1170, height=2532, x=1169, y=1)
        self.driver.request = Mock(return_value=self.size)

    @patch("simulator.finalize_video", return_value=dict(stopped=True, bytes=2048))
    def test_video_timeout(self, finalize):
        service = Service()
        service.archive = True
        service.video = (Mock(), Path("test.mp4"), 10)
        stop_video(service, expired=service.video)
        self.assertEqual(stop_video(service)["bytes"], 2048)
        self.assertEqual(stop_video(service), dict(stopped=False))
        finalize.assert_called_once()
        previous = (Mock(), Path("previous.mp4"), 12)
        service.video = (Mock(), Path("new.mp4"), 14)
        stop_video(service, expired=previous)
        self.assertIsNotNone(service.video)
        stop_video(service, expired=service.video)
        service.revoke()
        self.assertEqual(stop_video(service), dict(stopped=False))

    def test_unidentified_wda_keeps_classic_route(self):
        self.driver.session = None

        def respond(path, *args):
            if path == "/status":
                return {}
            if path == "/session":
                self.driver.session = "ours"
            return self.size

        self.driver.request = Mock(side_effect=respond)
        self.driver.enable()
        self.driver.send("tap", self.point, lambda: None)
        self.assertEqual(self.driver.request.call_args.args[0], "/session/ours/wda/tap")

    def test_fractional_coordinates(self):
        self.driver.send("tap", self.point, lambda: None)
        path, payload = self.driver.request.call_args.args
        self.assertEqual(path, "/session/ours/actions")
        move = payload["actions"][0]["actions"][0]
        self.assertEqual((move["x"], move["y"]), (1169 / 3, 1 / 3))

    def test_blocked_before_dispatch(self):
        for point in (dict(self.point, x=1170), dict(self.point, width=2532, height=1170)):
            with self.assertRaises(ValueError):
                self.driver.send("tap", point, lambda: None)
        with self.assertRaises(PermissionError):
            self.driver.send("tap", self.point, Mock(side_effect=PermissionError))
        self.assertTrue(
            all(c.args == ("/window/size",) for c in self.driver.request.call_args_list)
        )

    def test_no_retry(self):
        self.driver.request.side_effect = [self.size, TimeoutError(), self.size, None]
        with self.assertRaises(TimeoutError):
            self.driver.send("tap", self.point, lambda: None)
        self.assertEqual(self.driver.request.call_count, 2)
        self.driver.send("tap", self.point, lambda: None)
        self.assertEqual(self.driver.request.call_args.args[0], "/session/ours/wda/tap")

    def test_hold_and_swipe(self):
        self.driver.send("tap", dict(self.point, duration_ms=500), lambda: None)
        self.assertEqual(self.driver.request.call_args.args[0], "/session/ours/wda/touchAndHold")
        self.driver.send("swipe", dict(self.point, end_x=0, end_y=2531), lambda: None)
        path, args = self.driver.request.call_args.args
        self.assertTrue(path.endswith("/dragfromtoforduration"))
        self.assertEqual((args["toX"], args["toY"]), (0, 2531 / 3))

    def test_rotation_invalidates_size(self):
        stream = Stream(self.driver)
        for width, height in [(1170, 2532), (2532, 1170)]:
            header = bytes.fromhex("ffd8 ffe1 1002") + bytes(4096) + bytes.fromhex("ffc0 0011 08")
            stream.publish(header + height.to_bytes(2, "big") + width.to_bytes(2, "big"))
            self.assertEqual(stream.read("size"), dict(width=width, height=height))
            stream.read("size")["width"] = 0
            self.assertEqual(stream.read("size")["width"], width)


if __name__ == "__main__":
    main()
