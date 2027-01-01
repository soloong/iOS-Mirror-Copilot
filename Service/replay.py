"""One reviewed gesture plan at a time. Reports contain no screenshots or typed text."""

import hashlib
import json
import statistics
import threading
import uuid
from time import monotonic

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
        plan = args["plan"]
        self.package = plan["package"]
        self.rounds = args.get("rounds", 1)
        self.steps = plan["steps"]
        if (
            not self.package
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
            args_for(step)
        self.stop = threading.Event()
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
            completed_rounds=0,
            package=self.package,
            title=plan.get("title", ""),
        )

    def execute(self, service, stream, epoch):
        start = monotonic()
        times = []
        samples = []
        last_sample = 0

        def guard():
            service.authorized(stream, epoch)
            if self.stop.is_set() or monotonic() - start > 600:
                raise InterruptedError("Run stopped or time limit reached")
            if stream.driver.foreground() != self.package:
                raise RuntimeError("Foreground app changed")
            service.authorized(stream, epoch)
            if self.stop.is_set():
                raise InterruptedError("Run stopped")

        try:
            for cycle in range(self.rounds):
                for i, step in enumerate(self.steps):
                    self.data.update(cycle=cycle + 1, step=i + 1)
                    guard()
                    if self.metrics and monotonic() - last_sample >= 1 and len(samples) < 600:
                        samples.append(runtime(stream, self.package))
                        last_sample = monotonic()
                        guard()
                    sent = service.gesture(stream, step["action"], args_for(step), guard)
                    self.data["sent"] += 1
                    if "expect" in step:
                        # Ignore frames buffered before the WDA command completed.
                        stream.wait_after(sent, lambda: service.authorized(stream, epoch))
                        guard()
                        check = stream.check(step["expect"], guard)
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
            self.data.update(baseline=self.baseline, verdict=verdict, state="completed")
        except InterruptedError as exc:
            self.data.update(state="stopped", error=str(exc))
        except Exception as exc:
            self.data.update(
                state="failed",
                error=str(exc),
                diagnosis=dict(
                    step=self.data.get("step"),
                    round=self.data.get("cycle"),
                    stream=stream.health(),
                    reason=str(exc),
                ),
            )
            if str(exc) == "Assertion failed":
                self.data["diagnosis"]["conditions"] = check["hits"]
        finally:
            self.data["elapsed_ms"] = round((monotonic() - start) * 1000)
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
