"""Opt-in regression features shared by the two local runners."""

import json
import os
import re
import zipfile
from pathlib import Path
from time import sleep

import case_lab


def button_at(nodes, x, y):
    """Bind a unique button before sending input. Never capture arbitrary text fields."""
    hits = []
    for node in nodes:
        left, top, width, height = node["box"]
        if left <= x < left + width and top <= y < top + height:
            hits.append(node)
    if len(hits) != 1:
        return None
    hit = hits[0]
    for field in ("id", "text"):
        value = hit.get(field)
        if not value or len(value) > 100 or not value.isprintable():
            continue
        if re.search(r"@|://|[0-9]{4}|[0-9]([ -][0-9]){3}", value):
            continue
        if sum(n.get(field) == value for n in nodes) == 1:
            return {"role": "button", field: value}
    return None


def recorded(step, target):
    if step["action"] == "tap" and target:
        result = {"action": "tap", "target": target}
        for k in ("duration_ms", "delay_ms"):
            if k in step:
                result[k] = step[k]
        return result
    if step["action"] == "swipe":
        w, h = step["width"] - 1, step["height"] - 1
        if min(w, h) > 0:
            result = dict(
                action="swipe",
                relative=[step["x"] / w, step["y"] / h, step["end_x"] / w, step["end_y"] / h],
            )
            for k in ("duration_ms", "delay_ms"):
                if k in step:
                    result[k] = step[k]
            return result
    return step


def matrix(data, read, apply, guard, execute):
    """Only restore the captured settings. Restoration never sends an app gesture."""
    original = read()
    data["environments"] = []
    try:
        for name in ("light-default", "dark-large"):
            guard()
            row = {"preset": name, "state": "applying"}
            data["environments"].append(row)
            details = data.get("regression", data)
            details.pop("checkpoints", None)
            details.pop("checkpoint_round", None)
            try:
                actual = apply(name)
                if actual:
                    row.update(actual)
                sleep(0.8)
                guard()
                row["state"] = "running"
                execute()
                row["state"] = "completed"
            except BaseException:
                row["state"] = "failed"
                raise
            finally:
                row["checkpoints"] = list(data.get("regression", data).get("checkpoints", []))
    finally:
        data["restored"] = False
        apply(original)
        data["restored"] = read() == original
        if not data["restored"]:
            raise ValueError("Could not restore display settings. Check the device")


def bundle(data, video, guard):
    """Stream a trusted recorder output to a private ZIP. Never accept caller paths."""
    guard()
    video = Path(video)
    if (
        video.is_symlink()
        or not video.is_file()
        or not 0 < video.stat().st_size <= 512 * 1024 * 1024
    ):
        raise ValueError("Video missing or exceeds 512 MiB")
    report = case_lab.evidence([data])
    output = video.with_suffix(".zip")
    with output.open("xb") as f:
        os.fchmod(f.fileno(), 0o600)
        try:
            with zipfile.ZipFile(f, "w") as z:
                with video.open("rb") as source, z.open("replay.mp4", "w") as dest:
                    while True:
                        guard()
                        block = source.read(1024 * 1024)
                        if not block:
                            break
                        dest.write(block)
                for key, path in (
                    ("html", "report.html"),
                    ("markdown", "report.md"),
                    ("junit", "junit.xml"),
                ):
                    z.writestr(path, report[key])
                z.writestr(
                    "checkpoints.json",
                    json.dumps(
                        dict(
                            runs=report["runs"],
                            environments=data.get("environments", []),
                            restored=data.get("restored"),
                        )
                    ),
                )
            guard()
        except BaseException:
            output.unlink(missing_ok=True)
            raise
    return str(output)
