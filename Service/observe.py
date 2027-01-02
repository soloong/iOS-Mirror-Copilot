"""Bounded frame storage. Sampling timestamps use only the Mac monotonic clock."""

from vision import History, analyze
from catalog import validate
import http.client
import json
import os
import statistics
import subprocess
import threading
import xml.etree.ElementTree as ET
from collections import deque
from time import monotonic, sleep


def frame_dimensions(header):
    """Read WDA's PNG IHDR or JPEG SOF. Skip metadata without decoding pixels."""
    if header[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" and len(header) >= 24:
        return int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")
    if header[:2] != b"\xff\xd8":
        return None
    pos = 2
    while pos + 9 <= len(header) and header[pos] == 255:
        marker = header[pos + 1]
        length = int.from_bytes(header[pos + 2 : pos + 4], "big")
        if length < 2 or marker == 0xDA:
            break
        if marker in (0xC0, 0xC1, 0xC2) and length >= 8:
            height = int.from_bytes(header[pos + 5 : pos + 7], "big")
            width = int.from_bytes(header[pos + 7 : pos + 9], "big")
            return width, height
        pos += length + 2
    return None


class Stream:
    def __init__(self, driver):
        self.driver = driver
        self.frame = None
        self.updated = threading.Event()
        self.fresh = threading.Condition()
        self.history = History()
        self.count = 0
        self.arrivals = deque(maxlen=90)
        self.closed = False
        self.source = "MJPEG"
        self.error = ""
        self.stream_error = ""
        self.ocr_lock = threading.Lock()
        self.cache = None
        self.last_size = None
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
                except (
                    OSError,
                    ValueError,
                    EOFError,
                    http.client.HTTPException,
                ) as exc:
                    self.stream_error = f"{type(exc).__name__}: {exc}"
                if self.closed:
                    return
                self.source = "screenshot"
                for _ in range(4):
                    if self.closed:
                        return
                    self.publish(self.driver.screenshot())
                    sleep(0.25)
            # Reprobe MJPEG without retrying a gesture or creating a new session.
            while not self.closed:
                for _ in range(40):
                    if self.closed:
                        return
                    self.publish(self.driver.screenshot())
                    sleep(0.25)
                try:
                    for image in self.driver.frames():
                        if self.closed:
                            return
                        self.stream_error = ""
                        self.source = "MJPEG"
                        self.publish(image)
                except (OSError, ValueError, EOFError, http.client.HTTPException) as exc:
                    self.stream_error = str(exc)
                    self.source = "screenshot"
        except Exception as exc:
            self.error = str(exc)
            self.closed = True

    def publish(self, image):
        self.count += 1
        now = monotonic()
        self.arrivals.append(now)
        with self.fresh:
            self.frame = (self.count, now, image)
            self.fresh.notify_all()
        self.updated.set()
        self.history.push(self.frame)

    def wait_after(self, timestamp, guard, timeout=3):
        # Independent of the desktop's frame event, which the video sender clears.
        deadline = monotonic() + timeout
        while True:
            guard()
            with self.fresh:
                if self.current()[1] > timestamp:
                    return
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise RuntimeError("No fresh frame")
                self.fresh.wait(min(remaining, 0.1))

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
        if mode == "size":
            seq, _, image = self.current()
            cached = self.last_size
            if cached and cached[0] == seq:
                return cached[1].copy()
            dimensions = frame_dimensions(memoryview(image)[:65536])
            if dimensions and all(dimensions):
                result = dict(width=dimensions[0], height=dimensions[1])
                self.last_size = (seq, result)
                return result.copy()
        with self.ocr_lock:
            seq, _, image = self.current()
            if self.cache and self.cache[:2] == (seq, mode):
                return self.cache[2]
            command = [os.environ["IOS_READER"], "frame", mode]
            data = subprocess.run(command, input=image, capture_output=True, timeout=10, check=True)
            result = json.loads(data.stdout)
            self.cache = (seq, mode, result)
            return result

    def elements(self, contains="", *, parent_names=False):
        xml = self.driver.request("/source")
        nodes = []
        root = ET.fromstring(xml)
        parents = (
            {
                c: p.get("name", "")
                for p in root.iter()
                for c in p
                if p.get("type") != "XCUIElementTypeSecureTextField"
            }
            if parent_names
            else {}
        )
        for node in root.iter():
            info = node.attrib.copy()
            if parent_names:
                info["parent"] = parents.get(node, "")
            if info.get("type") == "XCUIElementTypeSecureTextField":
                for key in ("value", "name", "label"):
                    info.pop(key, None)
            if info.get("visible") != "false" and contains in " ".join(info.values()):
                nodes.append(info)
        return nodes[:1000]

    def check(self, step, guard, since=None):
        validate_step(step)
        start = monotonic()
        deadline = start + step.get("timeout_ms", 3000) / 1000
        # Only positive image assertions can use early frames. Absence and UI
        # hierarchy checks must reflect the live app after the command returned.
        early = []
        if since is not None and all(
            "ui" not in c and not c.get("absent") for c in step["conditions"]
        ):
            with self.history.lock:
                early = [f for f in self.history.frames if f[1] >= since][:4]
        while True:
            guard()
            frame = early.pop(0) if early else self.current()
            texts = nodes = None
            hits = []
            for condition in step["conditions"]:
                if "vision" in condition:
                    spec = condition["vision"]
                    op = spec["tool"]
                    ref = None if op == "find_color" else self.history.reference(spec)
                    hits.append(
                        analyze(frame, op, spec, ref)["matched"] != condition.get("absent", False)
                    )
                    continue
                if "ocr" in condition:
                    if texts is None:
                        texts = {}
                    key = tuple(condition.get("region", []))
                    if key not in texts:
                        texts[key] = analyze(frame, "ocr", condition)["lines"]
                    values = [
                        r["text"]
                        for r in texts[key]
                        if r["confidence"] >= condition.get("min_score", 0)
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
                    frame_id=frame[0],
                )
            if early:
                continue
            sleep(min(step.get("interval_ms", 200) / 1000, deadline - now))
            if monotonic() >= deadline:
                return dict(
                    matched=False,
                    elapsed_ms=round((monotonic() - start) * 1000),
                    hits=hits,
                    frame_id=frame[0],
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
        if isinstance(c, dict) and "vision" in c:
            spec = c["vision"]
            if (
                c.keys() - {"vision", "absent"}
                or type(c.get("absent", False)) != bool
                or not isinstance(spec, dict)
                or spec.get("tool") not in ("find_color", "find_image", "compare")
            ):
                raise ValueError("Invalid visual assertion")
            validate(spec["tool"], {k: v for k, v in spec.items() if k != "tool"})
            continue
        if isinstance(c, dict) and "region" in c:
            if "ocr" not in c:
                raise ValueError("Regions require OCR")
            validate("ocr", dict(region=c["region"]))
        if (
            not isinstance(c, dict)
            or c.keys() - {"ocr", "ui", "region", "absent", "exact", "min_score"}
            or len(c.keys() & {"ocr", "ui"}) != 1
        ):
            raise ValueError("Expected ocr or ui")
        if not isinstance(c.get("ocr", c.get("ui")), str) or not (c.get("ocr") or c.get("ui")):
            raise ValueError("Empty condition")
        if not 0 <= c.get("min_score", 0) <= 1 or any(
            type(c.get(k, False)) != bool for k in ["absent", "exact"]
        ):
            raise ValueError("Invalid matching options")
