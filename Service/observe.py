"""Bounded frame storage. Sampling timestamps use only the Mac monotonic clock."""

import http.client
import json
import os
import statistics
import subprocess
import threading
import xml.etree.ElementTree as ET
from collections import deque
from time import monotonic, sleep


class Stream:
    def __init__(self, driver):
        self.driver = driver
        self.frame = None
        self.count = 0
        self.arrivals = deque(maxlen=90)
        self.closed = False
        self.source = "MJPEG"
        self.error = ""
        self.stream_error = ""
        self.ocr_lock = threading.Lock()
        self.cache = None
        self.started = monotonic()

    def run(self):
        try:
            # WDA can accept HTTP before its video listener is ready.
            for attempt in range(3):
                if self.closed:
                    return
                try:
                    for image in self.driver.frames():
                        if self.closed:
                            return
                        self.source = "MJPEG"
                        self.stream_error = ""
                        self.publish(image)
                except (OSError, ValueError, EOFError, http.client.HTTPException) as exc:
                    self.stream_error = f"{type(exc).__name__}: {exc}"
                if self.closed:
                    return
                self.source = "screenshot"
                for _ in range(4):
                    if self.closed:
                        return
                    self.publish(self.driver.screenshot())
                    sleep(0.25)
            while not self.closed:
                self.publish(self.driver.screenshot())
                sleep(0.25)
        except Exception as exc:
            self.error = str(exc)
            self.closed = True

    def publish(self, image):
        self.count += 1
        now = monotonic()
        self.arrivals.append(now)
        self.frame = (self.count, now, image)

    def current(self):
        if self.closed or not self.frame or monotonic() - self.frame[1] > 3:
            raise RuntimeError(self.error or "等待新画面，请检查 WDA")
        return self.frame

    def health(self):
        times = list(self.arrivals)
        gaps = [(b - a) * 1000 for a, b in zip(times, times[1:])]
        return dict(
            frames=self.count,
            source=self.source,
            stream_error=self.stream_error,
            error=self.error,
            age_ms=round(1000 * (monotonic() - times[-1])) if times else None,
            fps=round(1000 / statistics.mean(gaps), 2) if gaps else None,
            interval_ms=round(statistics.median(gaps), 2) if gaps else None,
        )

    def read(self, mode="ocr"):
        with self.ocr_lock:
            seq, _, image = self.current()
            if self.cache and self.cache[:2] == (seq, mode):
                return self.cache[2]
            command = [os.environ["IOS_READER"], "frame", mode]
            data = subprocess.run(command, input=image, capture_output=True, timeout=10, check=True)
            result = json.loads(data.stdout)
            self.cache = (seq, mode, result)
            return result

    def elements(self, contains=""):
        xml = self.driver.request("/source")
        nodes = []
        for node in ET.fromstring(xml).iter():
            info = node.attrib.copy()
            if info.get("type") == "XCUIElementTypeSecureTextField":
                info.pop("value", None)
            if info.get("visible") != "false" and contains in " ".join(info.values()):
                nodes.append(info)
        return nodes[:1000]

    def check(self, step, guard):
        validate_step(step)
        start = monotonic()
        deadline = start + step.get("timeout_ms", 3000) / 1000
        while True:
            guard()
            texts = nodes = None
            hits = []
            for condition in step["conditions"]:
                if "ocr" in condition:
                    if texts is None:
                        texts = self.read()["lines"]
                    values = [
                        r["text"] for r in texts if r["confidence"] >= condition.get("min_score", 0)
                    ]
                    target = condition["ocr"]
                else:
                    if nodes is None:
                        nodes = self.elements()
                    values = [
                        n.get(k, "") for n in nodes for k in ("name", "label", "value", "type")
                    ]
                    target = condition["ui"]
                found = any(v == target if condition.get("exact") else target in v for v in values)
                hits.append(found != condition.get("absent", False))
            matched = (any if step.get("mode") == "any" else all)(hits)
            now = monotonic()
            guard()
            if matched or now >= deadline:
                return dict(
                    matched=matched and now <= deadline,
                    elapsed_ms=round((now - start) * 1000),
                    hits=hits,
                )
            sleep(min(step.get("interval_ms", 200) / 1000, deadline - now))
            if monotonic() >= deadline:
                return dict(
                    matched=False, elapsed_ms=round((monotonic() - start) * 1000), hits=hits
                )


def validate_step(step):
    if not isinstance(step, dict) or step.keys() - {
        "conditions",
        "timeout_ms",
        "mode",
        "interval_ms",
        "label",
    }:
        raise ValueError("Invalid assertion step")
    if (
        step.get("mode", "all") not in ("any", "all")
        or not 100 <= step.get("timeout_ms", 3000) <= 15000
    ):
        raise ValueError("Invalid mode or timeout")
    checks = step["conditions"]
    if (
        not isinstance(checks, list)
        or not 1 <= len(checks) <= 8
        or not 50 <= step.get("interval_ms", 200) <= 1000
    ):
        raise ValueError("Invalid conditions")
    for c in checks:
        if (
            not isinstance(c, dict)
            or c.keys() - {"ocr", "ui", "absent", "exact", "min_score"}
            or len(c.keys() & {"ocr", "ui"}) != 1
        ):
            raise ValueError("Expected ocr or ui")
        if not isinstance(c.get("ocr", c.get("ui")), str) or not (c.get("ocr") or c.get("ui")):
            raise ValueError("Empty condition")
        if not 0 <= c.get("min_score", 0) <= 1 or any(
            type(c.get(k, False)) != bool for k in ["absent", "exact"]
        ):
            raise ValueError("Invalid matching options")
