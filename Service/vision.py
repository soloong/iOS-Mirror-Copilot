"""Bounded in-memory observation. Never read paths supplied by clients."""

import base64
import json
import os
import re
import subprocess
import threading
from collections import deque
from time import monotonic, sleep

LIMIT = 16 * 1024 * 1024
workers = threading.BoundedSemaphore(2)


def rectangle(r):
    if (
        not isinstance(r, list)
        or len(r) != 4
        or not all(type(v) == int and 0 <= v <= 16384 for v in r)
        or min(r[2:]) == 0
    ):
        raise ValueError("Expected [x,y,width,height] in frame pixels")
    return r


def analyze(frame, op, args, reference=None):
    image = frame[2]
    q = dict(length=len(image), op=op, tolerance=args.get("tolerance", 0))
    if not 0 <= q["tolerance"] <= 255:
        raise ValueError("Tolerance must be 0–255")
    if "region" in args:
        q["region"] = rectangle(args["region"])
    if op == "find_color":
        if not re.fullmatch("#?[a-fA-F0-9]{6}", args["color"]):
            raise ValueError("Use #RRGGBB")
        q["rgb"] = int(args["color"].lstrip("#"), 16)
    if op == "find_image":
        q["template"] = rectangle(args["template"])
    if not workers.acquire(timeout=2):
        raise RuntimeError("Vision busy")
    try:
        proc = subprocess.run(
            [os.environ["IOS_READER"], "pixels", json.dumps(q)],
            input=image + (reference[2] if reference else b""),
            capture_output=True,
            timeout=6,
        )
        if proc.returncode:
            raise ValueError("Check region, rotation or narrow the search area")
        result = json.loads(proc.stdout)
    finally:
        workers.release()
    if op == "ocr":
        return dict(frame_id=frame[0], lines=result)
    if op == "find_color":
        result["matched"] = result["pixels"] >= args.get("min_pixels", 1)
    if op == "compare":
        result["matched"] = result["pixels"] <= args.get("max_pixels", 0)
    return dict(frame_id=frame[0], **result)


class History:
    def __init__(self):
        self.lock = threading.Lock()
        self.frames = deque()
        self.actions = deque(maxlen=100)
        self.enabled = False
        self.size = 0
        self.baseline = None
        self.pending = 0

    def toggle(self, enabled):
        with self.lock:
            self.enabled = enabled
            self.frames.clear()
            self.actions.clear()
            self.size = 0
            self.baseline = None

    def push(self, frame):
        with self.lock:
            if not self.enabled and not self.pending:
                return
            self.frames.append(frame)
            self.size += len(frame[2])
            while self.size > LIMIT or len(self.frames) > 90 or self.frames[0][1] < frame[1] - 8:
                self.size -= len(self.frames.popleft()[2])

    def record(self, name, args):
        with self.lock:
            if self.enabled:
                self.actions.append(
                    dict(
                        time=monotonic(),
                        action=name,
                        **{k: args[k] for k in ("x", "y", "end_x", "end_y") if k in args},
                    )
                )

    def reference(self, args):
        with self.lock:
            if "capture_id" in args:
                if self.enabled:
                    for f in self.frames:
                        if f[0] == args["capture_id"]:
                            return f
                raise ValueError("Capture unavailable or expired")
            if not self.baseline or args.get("baseline_id", self.baseline[0]) != self.baseline[0]:
                raise ValueError("Create a baseline first or check baseline_id")
            return self.baseline

    def timeline(self, args):
        if "capture_id" in args:
            f = self.reference(args)
            if args.get("ocr"):
                return analyze(f, "ocr", args)
            return dict(
                frame_id=f[0],
                data=base64.b64encode(f[2]).decode(),
                mimeType="image/jpeg" if f[2].startswith(b"\xff\xd8") else "image/png",
            )
        with self.lock:
            now = monotonic()
            return dict(
                enabled=self.enabled,
                bytes=self.size,
                frames=[
                    dict(capture_id=n, age_ms=round((now - t) * 1000))
                    for n, t, _ in self.frames
                    if self.enabled
                ],
                actions=[
                    dict(
                        age_ms=round((now - a["time"]) * 1000),
                        **{k: v for k, v in a.items() if k != "time"},
                    )
                    for a in self.actions
                ],
            )

    def sample(self, stream, args, guard, ref=None, start=None):
        mode = args.get("mode", "change")
        if mode == "baseline":
            with self.lock:
                self.baseline = stream.current()
                return dict(baseline_id=self.baseline[0])
        if mode == "compare":
            return analyze(stream.current(), "compare", args, self.reference(args))
        if (
            mode not in ("change", "stable")
            or not 100 <= args.get("timeout_ms", 3000) <= 15000
            or not 50 <= args.get("stable_ms", 400) <= 5000
        ):
            raise ValueError("Expected change/stable, timeout 100–15000 ms")
        start = start or monotonic()
        deadline = start + args.get("timeout_ms", 3000) / 1000
        if ref is None:
            ref = (
                self.reference(args)
                if ("baseline_id" in args or "capture_id" in args)
                else stream.current()
            )
        last = ref[0]
        steady = start
        with self.lock:
            self.pending += 1
        try:
            while monotonic() < deadline:
                guard()
                with self.lock:
                    frame = next((f for f in self.frames if f[0] > last and f[1] >= start), None)
                if not frame:
                    sleep(0.02)
                    continue
                last = frame[0]
                if frame[2] == ref[2]:
                    diff = dict(matched=True, pixels=0, ratio=0)
                else:
                    diff = analyze(frame, "compare", args, ref)
                if not diff["matched"] and mode == "stable":
                    steady = frame[1]
                    ref = frame
                elif (mode == "change" and not diff["matched"]) or (
                    mode == "stable" and (frame[1] - steady) * 1000 >= args.get("stable_ms", 400)
                ):
                    return dict(
                        matched=True,
                        frame_id=last,
                        elapsed_ms=round((frame[1] - start) * 1000),
                        pixels=diff["pixels"],
                    )
            return dict(matched=False, elapsed_ms=round((monotonic() - start) * 1000))
        finally:
            self.finish()

    def finish(self):
        with self.lock:
            self.pending -= 1
            if not self.pending and not self.enabled:
                self.frames.clear()
                self.size = 0
