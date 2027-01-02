"""One reviewed gesture plan at a time. Reports contain no screenshots or typed text."""

import simulator
import run_extras
import case_lab
import hashlib
import json
import statistics
import threading
import uuid
from time import monotonic, time

from performance import runtime
from catalog import validate
from observe import validate_step


def compare(values):
    if not 2 <= len(values) <= 8:
        raise ValueError("Expected 2–8 baselines")
    first = values[0]
    rows = []
    for current in values[1:]:
        if any(first[k] != current[k] for k in ("case", "rounds", "device")):
            raise ValueError("Different device, plan or rounds")
        old, new = first["response_ms"], current["response_ms"]
        if old is None or new is None:
            verdict = "insufficient_data"
        else:
            verdict = "regression" if new - old > max(100, old * 0.2) else "within_limits"
        metrics = {}
        for key in ("cpu_percent", "rss_kib", "wda_roundtrip_ms"):
            if key in first and key in current:
                metrics[key] = dict(
                    before=first[key], after=current[key], delta=current[key] - first[key]
                )
        rows.append(dict(before=old, after=new, verdict=verdict, metrics=metrics))
    return dict(comparisons=rows)


class Run:
    def __init__(self, args, stream):
        if args["confirm"] is not True:
            raise ValueError("Review and confirm the plan first")
        plan = case_lab.platform_plan(args["plan"], "ios")
        self.package = plan["package"]
        self.rounds = args.get("rounds", 1)
        self.steps = plan["steps"]
        if (
            not self.package
            or type(self.rounds) is not int
            or not 1 <= self.rounds <= 1000
            or not isinstance(self.steps, list)
            or not 1 <= len(self.steps) <= 100
        ):
            raise ValueError("Invalid plan size")
        for step in self.steps:
            if (
                step["action"] not in ("tap", "swipe")
                or type(step.get("delay_ms", 0)) != int
                or not 0 <= step.get("delay_ms", 0) <= 10000
            ):
                raise ValueError("Expected tap or swipe and delay_ms <= 10000")
            if "expect" in step:
                validate_step(step["expect"])
            if not ("target" in step or "relative" in step):
                args_for(step)
        self.stop = threading.Event()
        self.video = args.get("video", False)
        self.matrix = args.get("matrix", False)
        if self.matrix and (
            self.rounds != 1
            or args.get("baseline")
            or any("target" not in s and "relative" not in s for s in self.steps)
        ):
            raise ValueError("Matrix requires one portable round without baseline")
        self.reference = args.get("baseline")
        self.metrics = args.get("metrics", False)
        self.baseline = dict(
            case=hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest(),
            rounds=self.rounds,
            device=hashlib.sha256(stream.driver.serial.encode()).hexdigest()[:16],
            response_ms=None,
        )
        if self.reference is not None:
            compare([self.reference, self.baseline])
        self.data = dict(
            run_id=uuid.uuid4().hex,
            state="running",
            sent=0,
            steps=len(self.steps),
            checkpoint_keys=case_lab.checkpoint_keys(args["plan"]),
            completed_rounds=0,
            package=self.package,
            title=plan.get("title", ""),
        )

    def execute(self, service, stream, epoch):
        start = monotonic()
        times = []
        samples = []
        last_sample = 0
        check = None

        def guard():
            service.authorized(stream, epoch)
            if self.stop.is_set() or monotonic() - start > 600:
                raise InterruptedError("Run stopped or time limit reached")
            if stream.driver.foreground() != self.package:
                raise RuntimeError("Foreground app changed")
            service.authorized(stream, epoch)
            if self.stop.is_set():
                raise InterruptedError("Run stopped")

        def run_once():
            times.clear()
            samples.clear()
            self.data.pop("checkpoints", None)
            self.data.pop("checkpoint_round", None)
            nonlocal last_sample, check
            last_sample = 0
            for cycle in range(self.rounds):
                for i, step in enumerate(self.steps):
                    self.data.update(cycle=cycle + 1, step=i + 1)
                    guard()
                    if self.metrics and monotonic() - last_sample >= 1 and len(samples) < 600:
                        samples.append(runtime(stream, self.package))
                        last_sample = monotonic()
                        guard()
                    if "relative" in step:
                        args = case_lab.swipe(step, **stream.read("size"))
                    elif "target" in step:
                        args = case_lab.resolve(step, lambda t, _: locate(stream, t), guard)
                        args["duration_ms"] = step.get("duration_ms", 0)
                    else:
                        args = args_for(step)
                    sent = service.gesture(stream, step["action"], args, guard)
                    sent_wall = round(time() * 1000)
                    self.data["sent"] += 1
                    if "expect" in step:
                        # Ignore frames buffered before the WDA command completed.
                        stream.wait_after(sent, lambda: service.authorized(stream, epoch))
                        guard()
                        check = stream.check(step["expect"], guard)
                        case_lab.mark(
                            self.data,
                            cycle + 1,
                            i + 1,
                            check["matched"],
                            (monotonic() - sent) * 1000,
                            sent_wall,
                        )
                        if not check["matched"]:
                            raise RuntimeError("Assertion failed")
                        times.append(round((monotonic() - sent) * 1000))
                    # The default delay spaces gestures; explicit delays also apply after the last.
                    last = i + 1 == len(self.steps) and cycle + 1 == self.rounds
                    if self.stop.wait(step.get("delay_ms", 0 if last else 250) / 1000):
                        raise InterruptedError("Stopped")
                self.data["completed_rounds"] += 1
            guard()
            if self.metrics:
                samples.append(runtime(stream, self.package))
                guard()
                for key in ("cpu_percent", "rss_kib", "wda_roundtrip_ms"):
                    vals = [s[key] for s in samples if key in s]
                    if vals:
                        self.baseline[key] = statistics.median(vals)
                self.data["sample_count"] = len(samples)
                self.data["version"] = samples[-1].get("version")
            self.baseline["response_ms"] = statistics.median(times) if times else None
            verdict = "passed" if times else "unverified"
            if self.reference:
                diff = compare([self.reference, self.baseline])["comparisons"][0]
                self.data["comparison"] = diff
                if diff["verdict"] == "regression":
                    verdict = "regression"
            self.data.update(verdict=verdict)
            if not self.matrix:
                self.data["baseline"] = self.baseline

        state = "failed"
        recording = None
        try:
            if self.video or self.matrix:
                guard()
                device = service.simulator
                if not device or simulator.bind(stream) != device:
                    raise PermissionError("Simulator binding changed")
            if self.video:
                simulator.perform(
                    service, stream, "video_start", dict(seconds=120), guard, self.root
                )
                recording = service.video
            if self.matrix:
                read, apply = display_settings(device, guard)
                run_extras.matrix(self.data, read, apply, guard, run_once)
            else:
                run_once()
            state = "completed"
        except InterruptedError as exc:
            state = "stopped"
            self.data.update(error=str(exc))
        except Exception as exc:
            self.data.update(
                error=str(exc),
                diagnosis=dict(
                    step=self.data.get("step"),
                    round=self.data.get("cycle"),
                    stream=stream.health(),
                    reason=str(exc),
                ),
            )
            history = getattr(stream, "history", None)
            if history and history.enabled:
                frames = history.timeline({})["frames"]
                self.data["diagnosis"]["recent_frames"] = frames[-5:]
            else:
                self.data["diagnosis"]["timeline"] = "not enabled"
            if str(exc) == "Assertion failed":
                self.data["diagnosis"]["conditions"] = check["hits"]
        finally:
            self.data["elapsed_ms"] = round((monotonic() - start) * 1000)
            try:
                if recording:
                    saved = simulator.stop_video(service, expired=recording)
                    service.authorized(stream, epoch)
                    if not service.archive or not saved.get("bytes"):
                        raise ValueError("Video unavailable, interrupted or timed out")
                    self.data["evidence_zip"] = run_extras.bundle(
                        dict(self.data, state=state),
                        saved["file"],
                        lambda: service.authorized(stream, epoch),
                    )
            except Exception as exc:
                self.data["evidence_error"] = str(exc)
                state = "failed"
            finally:
                self.data["state"] = state
                service.writer.release()


def args_for(step):
    args = validate(
        step["action"],
        {k: v for k, v in step.items() if k not in ("delay_ms", "expect", "action")},
    )
    for axis, size in [("x", "width"), ("y", "height")]:
        if not 0 <= args[axis] < args[size] or not 0 <= args.get("end_" + axis, 0) < args[size]:
            raise ValueError("Invalid plan coordinates")
    return args


def locate(stream, target):
    nodes = stream.elements(parent_names="parent" in target)
    if len(nodes) >= 1000 or any(
        n.get("type") in ("XCUIElementTypeAlert", "XCUIElementTypeSheet") for n in nodes
    ):
        raise ValueError("Incomplete hierarchy or modal overlay. Review target manually")
    if not {"id", "role", "parent"}.intersection(target):
        frame = stream.read()
        hits = [
            r
            for r in frame["lines"]
            if r["text"] == target["text"]
            and case_lab.in_region(target, r["box"], frame["width"], frame["height"])
        ]
        point = case_lab.unique_box([r["box"] for r in hits], frame["width"], frame["height"])
        if (
            point
            and hits[0]["confidence"] >= 0.8
            and not any(n.get("type") == "XCUIElementTypeKeyboard" for n in nodes)
        ):
            return point
        # Low confidence OCR cannot authorize a tap. Require a unique, enabled button.
        target = dict(target, role="XCUIElementTypeButton")
    size = stream.read("size")
    window = stream.driver.request("/window/size")
    sx, sy = (size[d] / window[d] for d in ("width", "height"))
    boxes = []
    for node in nodes:
        if node.get("enabled") == "false" or node.get("type") == "XCUIElementTypeSecureTextField":
            continue
        if "parent" in target and node.get("parent") != target["parent"]:
            continue
        if "role" in target and node.get("type") != target["role"]:
            continue
        if (
            node.get("name") == target["id"]
            if "id" in target
            else node.get("label") == target["text"]
        ):
            boxes.append(
                [
                    round(float(node[k]) * scale)
                    for k, scale in zip(("x", "y", "width", "height"), (sx, sy, sx, sy))
                ]
            )
    boxes = [b for b in boxes if case_lab.in_region(target, b, **size)]
    point = case_lab.unique_box(boxes, **size)
    for node in nodes:
        if (
            point
            and node.get("type") == "XCUIElementTypeKeyboard"
            and point["y"] >= float(node["y"]) * sy
        ):
            raise ValueError("Keyboard may cover the target")
    return point


def display_settings(device, guard):
    def read():
        style, size = (
            simulator.simctl("ui", device, key).strip() for key in ("appearance", "content_size")
        )
        if style not in ("light", "dark") or size in ("unknown", "unsupported", ""):
            raise ValueError("Unsupported simulator display settings")
        return style, size

    def apply(preset):
        restoring = isinstance(preset, tuple)
        style, size = (
            preset
            if restoring
            else {"light-default": ("light", "large"), "dark-large": ("dark", "extra-extra-large")}[
                preset
            ]
        )
        for key, value in (("appearance", style), ("content_size", size)):
            if not restoring:
                guard()
            simulator.simctl("ui", device, key, value)
        if read() != (style, size):
            raise ValueError("Display preset did not apply")

    return read, apply
