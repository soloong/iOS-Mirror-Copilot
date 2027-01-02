import json
import unittest
import xml.etree.ElementTree as ET

import case_lab as lab


def report(passed=True):
    data = dict(
        state="completed" if passed else "failed",
        steps=1,
        verdict="passed" if passed else "failed",
        error="PRIVATE",
    )
    lab.mark(data, 1, 1, passed, 91, 1000)
    return data


class CaseReview(unittest.TestCase):
    def test_outcomes(self):
        failure = report(False)
        ok = report()
        unknown = dict(ok, steps=2)
        denied = dict(state="failed", error="permission denied PRIVATE")
        data = lab.evidence([failure, ok, unknown, denied])
        self.assertEqual(1, data["first_difference"])
        self.assertFalse(data["passed"])
        self.assertNotIn("PRIVATE", json.dumps(data))
        self.assertFalse(lab.evidence([failure, failure])["passed"])
        totals = ET.fromstring(data["junit"]).attrib
        self.assertEqual(["1", "1", "1"], [totals[k] for k in ("failures", "skipped", "errors")])
        with self.assertRaises(ValueError):
            lab.evidence([dict(ok, checkpoint_keys=["open"]), dict(ok, checkpoint_keys=["close"])])

    def test_har(self):
        row = dict(
            startedDateTime="1970-01-01T00:00:01.010Z",
            time=45,
            request={"url": "PRIVATE"},
            response={"status": 500, "content": "PRIVATE"},
        )
        data = lab.evidence([report()], dict(log=dict(entries=[row])))
        self.assertEqual([[1, 1]], data["network"]["failures"][0]["time_overlap_only"])
        self.assertNotIn("PRIVATE", json.dumps(data))

    def test_no_guessing(self):
        with self.assertRaises(ValueError):
            lab.unique_box([[1, 1, 3, 2]] * 2, 10, 20)
        with self.assertRaises(ValueError):
            lab.unique_box([[1, 1, 30, 2]], 10, 20)
        with self.assertRaises(PermissionError):
            lab.resolve({}, lambda *_: {}, lambda: (_ for _ in ()).throw(PermissionError()))
        for bad in ["runScript: example.js", "tapOn: .*", "assertVisible: Ready", "launchApp"]:
            with self.assertRaises(ValueError):
                lab.load_maestro("appId: org.example\n---\n- " + bad)
        steps = lab.load_maestro("appId: org.example\n---\n- tapOn: Run\n- assertVisible: Done")[
            "steps"
        ]
        self.assertTrue(steps[0]["expect"]["conditions"][0]["exact"])

    def test_portable(self):
        plan = dict(
            package={"android": "org.demo", "ios": "org.example"},
            steps=[
                dict(action="swipe", x=10, y=50, end_x=10, end_y=1, width=100, height=101),
                dict(
                    action="tap",
                    x=10,
                    y=20,
                    width=100,
                    height=101,
                    expect={"conditions": [{"label": "Ready"}]},
                ),
            ],
        )
        with self.assertRaises(ValueError):
            lab.portable(plan, {}, "android")
        req = dict(
            operation="portable", plan=plan, bindings={"2": {"android_id": "a", "ios_id": "i"}}
        )
        result = lab.review(req, "android")
        self.assertTrue(result["review_required"])
        matrix = lab.review(dict(operation="matrix", plan=result["plan"]), "ios")
        self.assertEqual("i", matrix["ios"]["steps"][1]["target"]["id"])
        self.assertEqual("a", matrix["android"]["steps"][1]["target"]["id"])
        self.assertEqual(100, lab.swipe(matrix["ios"]["steps"][0], 200, 201)["y"])
        self.assertNotIn("x", matrix["ios"]["steps"][1])
        self.assertIn("x", plan["steps"][1])

    def test_invalid_target(self):
        for target in [{}, {"id": False}, {"text": "x", "other": "bad"}]:
            with self.assertRaises(ValueError):
                lab.platform_plan(
                    dict(package="org.app", steps=[dict(action="tap", target=target)]), "ios"
                )
        for pts in [[1, 0, -1, 0], [False, 0, 0, 0], [0, 0, 1]]:
            with self.assertRaises(ValueError):
                lab.platform_plan(
                    dict(package="org.app", steps=[dict(action="swipe", relative=pts)]), "android"
                )

    def test_region_and_targets(self):
        target = dict(region=[0, 0.5, 1, 0.5])
        self.assertFalse(lab.in_region(target, [1, 1, 3, 2], 10, 10))
        self.assertTrue(lab.in_region(target, [1, 5, 3, 2], 10, 10))
        with self.assertRaises(ValueError):
            lab.review({"operation": "network", "har": {}, "shell": "bad"}, "android")
        step = dict(action="tap", target={"role": "button", "text": "Run", "parent": "row"})
        for p in ("ios", "android"):
            mapped = lab.platform_plan(dict(package="app.demo", steps=[step]), p)
            self.assertEqual(mapped["steps"][0]["target"]["parent"], "row")


class Extras(unittest.TestCase):
    def test_scoped_rollback(self):
        from run_extras import matrix
        from unittest.mock import patch

        for reason in (PermissionError, InterruptedError, RuntimeError):
            data = {}
            config = [("original", "size")]

            def cancel():
                raise reason("abort")

            with patch("run_extras.sleep"), self.assertRaises(reason):
                matrix(data, lambda: config[-1], config.append, lambda: None, cancel)
            self.assertEqual(config, [config[0], "light-default", config[0]])
            self.assertTrue(data["restored"])
            self.assertEqual(data["environments"][0]["state"], "failed")

    def test_only_unique_button(self):
        from run_extras import button_at, recorded

        buttons = [dict(text="Open", box=[0, 0, 40, 50]), dict(text="Open", box=[50, 0, 40, 50])]
        self.assertIsNone(button_at(buttons, 10, 20))
        buttons[0]["id"] = "go"
        target = button_at(buttons, 10, 20)
        self.assertEqual(target, dict(id="go", role="button"))
        self.assertEqual(
            recorded(dict(action="tap", x=2, y=3), target), dict(action="tap", target=target)
        )
        self.assertIsNone(button_at([dict(text="123456", box=[0, 0, 50, 40])], 10, 10))

    def test_bundle_rollback(self):
        import run_extras
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from zipfile import ZipFile

        with TemporaryDirectory() as d:
            video = Path(d) / "test.mp4"
            video.write_bytes(b"fixture")
            counter = iter([True, False])

            def guard():
                if not next(counter):
                    raise PermissionError()

            with self.assertRaises(PermissionError):
                run_extras.bundle(report(), video, guard)
            self.assertFalse(video.with_suffix(".zip").exists())
            with ZipFile(run_extras.bundle(report(False), video, lambda: None)) as z:
                self.assertEqual(z.read("replay.mp4"), b"fixture")
                self.assertIn(b"<failure", z.read("junit.xml"))
                self.assertNotIn(b"PRIVATE", z.read("checkpoints.json"))
