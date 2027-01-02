"""Shared review format. No device calls, file paths, shell commands or model calls."""

import html
import json
from datetime import datetime
import re
import xml.etree.ElementTree as ET


def require(ok, message):
    if not ok:
        raise ValueError(message)


def label(value):
    require(
        isinstance(value, str) and value.strip() and value.isprintable() and len(value) <= 180,
        "Expected a short printable label",
    )
    return value


def platform_plan(plan, platform):
    require(
        isinstance(plan, dict)
        and isinstance(plan.get("steps"), list)
        and 1 <= len(plan["steps"]) <= 100,
        "Expected 1-100 steps",
    )
    package = plan.get("package")
    if isinstance(package, dict):
        require(set(package) <= {"android", "ios"}, "Unknown platform")
        package = package.get(platform)
    label(package)
    steps = []
    for index, raw in enumerate(plan["steps"], 1):
        require(
            isinstance(raw, dict) and raw.get("action") in ("tap", "swipe", "click_text", "key"),
            f"Invalid step {index}",
        )
        require(platform == "android" or raw["action"] != "key", "Android keys are not portable")
        step = dict(raw)
        if "checkpoint" in step:
            require(
                re.fullmatch(r"[a-zA-Z0-9_.-]{1,60}", label(step.pop("checkpoint"))),
                "Expected a short public checkpoint ID",
            )
        expect = step.get("expect")
        if isinstance(expect, dict) and isinstance(expect.get("conditions"), list):
            conditions = []
            for c in expect["conditions"]:
                if isinstance(c, dict) and "label" in c:
                    require(set(c) <= {"label", "exact", "absent"}, "Invalid label assertion")
                    c = dict(c)
                    c["ui"] = label(c.pop("label"))
                    if platform == "android":
                        c["field"] = "text"
                conditions.append(c)
            step["expect"] = dict(expect, conditions=conditions)
        if step.get("action") == "click_text":
            require("target" not in step, "Choose one target")
            step.update(action="tap", target={"text": step.pop("text", None)})
        if "target" in step:
            require(
                step.get("action") == "tap"
                and not set(step)
                - {"action", "target", "delay_ms", "expect", "wait_ms", "duration_ms"},
                "A semantic tap cannot include fallback coordinates",
            )
            t = step["target"]
            require(
                isinstance(t, dict)
                and not set(t) - {"text", "id", "android_id", "ios_id", "role", "parent", "region"},
                "Use text, id, android_id, ios_id or role",
            )
            for key, value in t.items():
                if key == "region":
                    require(
                        isinstance(value, list)
                        and len(value) == 4
                        and all(type(n) in (int, float) and 0 <= n <= 1 for n in value)
                        and value[2] > 0
                        and value[3] > 0
                        and value[0] + value[2] <= 1
                        and value[1] + value[3] <= 1,
                        "Expected normalized [left,top,width,height]",
                    )
                else:
                    label(value)
            ident = t.get(platform + "_id", t.get("id"))
            require(ident or t.get("text"), "No target for " + platform)
            # With a platform identifier the label is a fallback on other platforms only.
            step["target"] = {"id": ident} if ident else {"text": t["text"]}
            for key in ("parent", "region"):
                if key in t:
                    step["target"][key] = t[key]
            if t.get("role"):
                role = t["role"]
                if role == "button":
                    role = (
                        "android.widget.Button"
                        if platform == "android"
                        else "XCUIElementTypeButton"
                    )
                step["target"]["role"] = role
            wait = step.get("wait_ms", 10000)
            require(type(wait) is int and 100 <= wait <= 15000, "Invalid wait_ms")
        if "relative" in step:
            pts = step["relative"]
            require(
                step.get("action") == "swipe"
                and set(step) <= {"action", "relative", "duration_ms", "expect", "delay_ms"}
                and isinstance(pts, list)
                and len(pts) == 4
                and all(type(v) in (int, float) and 0 <= v <= 1 for v in pts),
                "Expected swipe [x,y,end_x,end_y] in 0..1",
            )
        if "wait_ms" in step:
            require("target" in step, "wait_ms requires target")
        if "target" in step or "relative" in step:
            ms = step.get("duration_ms", 200 if "relative" in step else 0)
            require(type(ms) is int and 0 <= ms <= 3000, "Invalid duration")
        steps.append(step)
    checkpoint_keys(plan)
    return dict(plan, package=package, steps=steps)


def checkpoint_keys(plan):
    keys = [s.get("checkpoint") for s in plan["steps"]]
    if all(k is None for k in keys):
        return None
    require(all(keys) and len(set(keys)) == len(keys), "Assign unique IDs to all steps or none")
    return keys


def swipe(step, width, height):
    x, y, u, v = step["relative"]
    return dict(
        x=round(x * (width - 1)),
        y=round(y * (height - 1)),
        end_x=round(u * (width - 1)),
        end_y=round(v * (height - 1)),
        width=width,
        height=height,
        duration_ms=step.get("duration_ms", 200),
    )


def in_region(target, box, width, height):
    if "region" not in target:
        return True
    x, y, w, h = box
    left, top, rw, rh = target["region"]
    return left <= (x + w / 2) / width < left + rw and top <= (y + h / 2) / height < top + rh


def unique_box(candidates, width, height):
    if not candidates:
        return None
    require(len(candidates) == 1, "Ambiguous target. No input sent")
    x, y, w, h = candidates[0]
    require(0 <= x < x + w <= width and 0 <= y < y + h <= height, "Target outside screen")
    return dict(x=int(x + w / 2), y=int(y + h / 2), width=width, height=height)


def load_maestro(source):
    """Strict scalar subset. Reject unknown commands rather than dropping steps."""
    require(isinstance(source, str) and len(source) <= 32000, "Invalid Maestro input")
    package = None
    actions = []
    body = False
    for n, line in enumerate(source.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        error = f"Unsupported Maestro syntax on line {n}. No steps executed"
        if not body:
            if package and line == "---":
                body = True
                continue
            match = re.fullmatch(r"appId:\s*([\w.-]+)", line)
            require(match and not package, error)
            package = match[1]
            continue
        m = re.fullmatch(r"-\s+(tapOn|assertVisible|assertNotVisible|swipe):\s+(.+)", line)
        require(m, error)
        cmd, value = m.groups()
        if value.startswith('"'):
            try:
                value = json.loads(value)
            except ValueError:
                raise ValueError(error) from None
        elif value.startswith("'") and value.endswith("'") and value.count("'") == 2:
            value = value[1:-1]
        else:
            require(re.fullmatch(r"[\w .-]+", value), error)
        require(
            isinstance(value, str)
            and "$" not in value
            and not re.search(r"[.*+?{}\[\]()|^\\]", value),
            error,
        )
        label(value)
        if cmd == "tapOn":
            actions.append(dict(action="tap", target=dict(text=value)))
        elif cmd == "swipe":
            directions = {
                "UP": [0.5, 0.8, 0.5, 0.3],
                "DOWN": [0.5, 0.3, 0.5, 0.8],
                "LEFT": [0.8, 0.5, 0.3, 0.5],
                "RIGHT": [0.3, 0.5, 0.8, 0.5],
            }
            require(value in directions, error)
            actions.append(dict(action="swipe", relative=directions[value]))
        else:
            require(actions and "expect" not in actions[-1], error)
            actions[-1]["expect"] = dict(
                conditions=[dict(ocr=value, exact=True, absent=cmd == "assertNotVisible")]
            )
    require(body and 1 <= len(actions) <= 100, "Expected appId, --- and 1-100 actions")
    return dict(package=package, steps=actions)


def safe_har(har, reports=()):
    """Summarize only status/timing. Even paths, query keys and hosts can contain secrets."""
    require(isinstance(har, dict) and isinstance(har.get("log"), dict), "Expected HAR log")
    entries = har["log"].get("entries")
    require(isinstance(entries, list) and len(entries) <= 2000, "Expected at most 2000 HAR entries")
    rows = []
    for n, item in enumerate(entries, 1):
        require(
            isinstance(item, dict) and isinstance(item.get("response"), dict), "Invalid HAR entry"
        )
        status = item["response"].get("status")
        ms = item.get("time", -1)
        require(
            type(status) is int
            and 0 <= status <= 599
            and type(ms) in (int, float)
            and -1 <= ms <= 86400000,
            "Invalid HAR status or time",
        )
        row = dict(index=n, status=status, ms=round(ms) if ms >= 0 else None)
        try:
            stamp = datetime.fromisoformat(item["startedDateTime"].replace("Z", "+00:00"))
            if stamp.tzinfo:
                at = stamp.timestamp() * 1000
                overlaps = []
                for run, report in enumerate(reports, 1):
                    for c in report.get("regression", report).get("checkpoints", []):
                        start = c.get("sent_at_ms")
                        if type(start) is int and start <= at <= start + c["ms"]:
                            overlaps.append([run, c["step"]])
                if overlaps:
                    row["time_overlap_only"] = overlaps[:8]
        except (AttributeError, KeyError, ValueError, OverflowError, OSError):
            pass
        rows.append(row)
    return dict(
        total=len(rows),
        errors=sum(not r["status"] or r["status"] >= 400 for r in rows),
        slowest=sorted(rows, key=lambda r: r["ms"] or 0, reverse=True)[:10],
        failures=[r for r in rows if not r["status"] or r["status"] >= 400][:32],
    )


def mark(data, cycle, step, passed, ms, sent_at_ms=None):
    # Bound memory even for long stress tests. Retain every checkpoint of the latest round.
    if data.get("checkpoint_round") != cycle:
        data.update(checkpoint_round=cycle, checkpoints=[])
    data["checkpoints"].append(
        dict(step=step, passed=bool(passed), ms=max(0, round(ms)), sent_at_ms=sent_at_ms)
    )


def category(reason):
    s = str(reason).lower()
    for kind, keywords in [
        ("permission", ("permission", "authoriz", "grant", "授权", "automation")),
        ("assertion", ("assertion failed",)),
        ("app", ("crash", "anr", "process missing")),
        ("target", ("target", "ambiguous", "foreground", "geometry", "orientation")),
        ("transport", ("connection", "stream", "adb", "wda", "socket", "disconnect")),
    ]:
        if any(k in s for k in keywords):
            return kind
    return "execution"


def summarize(report):
    require(isinstance(report, dict), "Expected report")
    run = report.get("regression", report)
    require(isinstance(run, dict), "Invalid regression")
    state = report.get("state")
    require(state in ("completed", "failed", "stopped"), "Expected a terminal run")
    checks = run.get("checkpoints", [])
    require(isinstance(checks, list) and len(checks) <= 100, "Invalid checkpoints")
    clean = []
    for c in checks:
        require(
            isinstance(c, dict)
            and type(c.get("step")) is int
            and 1 <= c["step"] <= 100
            and type(c.get("passed")) is bool
            and type(c.get("ms")) is int
            and 0 <= c["ms"] <= 3600000,
            "Invalid checkpoint",
        )
        require(not clean or c["step"] > clean[-1]["step"], "Duplicate or unordered checkpoints")
        clean.append(dict(step=c["step"], passed=c["passed"], ms=c["ms"]))
    verdict = run.get("verdict")
    failed = next((x["step"] for x in clean if not x["passed"]), None)
    if state == "stopped":
        outcome = "stopped"
    elif failed:
        outcome = "assertion"
    elif state == "failed" or verdict == "failed":
        outcome = category(report.get("error"))
    elif verdict == "regression":
        outcome = "regression"
    elif (
        not clean
        or verdict not in ("passed", "within_limits")
        or len(clean) != run.get("steps", len(clean))
    ):
        outcome = "unverified"
    else:
        outcome = "passed"
    index = failed or run.get("step")
    count = run.get("steps", 100)
    require(
        type(count) is int and 1 <= count <= 100 and all(c["step"] <= count for c in clean),
        "Invalid step count",
    )
    sent = run.get("sent")
    return dict(
        outcome=outcome,
        sent=sent if type(sent) is int and 0 <= sent <= 100000 else None,
        step=index if type(index) is int and 1 <= index <= 100 else None,
        checkpoints=clean,
    )


def evidence(reports, har=None):
    require(isinstance(reports, list) and 1 <= len(reports) <= 8, "Expected 1-8 reports")
    runs = [summarize(r) for r in reports]
    keys = [r.get("regression", r).get("checkpoint_keys") for r in reports]
    if any(k is not None for k in keys):
        require(
            all(isinstance(k, list) and k and k == keys[0] for k in keys),
            "Checkpoint IDs differ. Review the plans before comparing",
        )
    suite = ET.Element("testsuite", name="Mirror Copilot", tests=str(len(runs)))
    counts = {"skipped": 0, "failure": 0, "error": 0}
    md = ["# Mirror Copilot", "", "| Run | Outcome | Step |", "|---|---|---|"]
    for n, r in enumerate(runs, 1):
        case = ET.SubElement(suite, "testcase", name=f"run-{n}", classname="MirrorCopilot")
        out = r["outcome"]
        if out != "passed":
            tag = (
                "failure"
                if out in ("assertion", "regression", "app")
                else "skipped"
                if out == "unverified"
                else "error"
            )
            counts[tag] += 1
            ET.SubElement(case, tag, message=out + " step " + str(r["step"] or "-"))
        md.append(f"| {n} | {out} | {r['step'] or '-'} |")
    suite.attrib.update(
        failures=str(counts["failure"]), errors=str(counts["error"]), skipped=str(counts["skipped"])
    )
    first = None
    if len(runs) > 1:
        maps = [{c["step"]: c["passed"] for c in r["checkpoints"]} for r in runs]
        for index in sorted(set().union(*maps)):
            if len({m.get(index) for m in maps}) > 1:
                first = index
                break
    md.extend(
        [
            "",
            "## Checkpoints",
            "",
            "| Step | " + " | ".join(f"Run {n + 1}" for n in range(len(runs))) + " |",
            "|---|" + "---|" * len(runs),
        ]
    )
    maps = [{c["step"]: c for c in r["checkpoints"]} for r in runs]
    for i in sorted(set().union(*maps)):
        cells = [
            ("pass" if m[i]["passed"] else "fail") + f" ({m[i]['ms']} ms)" if i in m else "—"
            for m in maps
        ]
        md.append(f"| {i} | " + " | ".join(cells) + " |")
    md.extend(
        [
            "",
            "First different step: " + str(first or "none"),
            "Only checkpoint outcomes are compared. No screen, log or request content is included.",
        ]
    )
    page = [
        '<!doctype html><meta charset="utf-8"><title>Mirror Copilot</title>',
        "<style>body{font:16px system-ui;margin:5%;color:#192633}table{border-collapse:collapse}",
        "td,th{padding:12px;border:1px solid #bfcbd6}th{background:#edf5fb}strong{color:#ad273b}</style>",
        "<h1>Mirror Copilot</h1>",
    ]
    for line in md[2:]:
        if line.startswith("|---"):
            continue
        if line.startswith("|"):
            cells = [html.escape(c.strip()) for c in line[1:-1].split("|")]
            tag = "th" if cells[0] in ("Run", "Step") else "td"
            if tag == "th":
                page.append("<table>")
            page.append("<tr>")
            for cell in cells:
                if cell.startswith("fail") or cell == "assertion":
                    cell = "<strong>" + cell + "</strong>"
                page.append(f"<{tag}>{cell}</{tag}>")
            page.append("</tr>")
        elif not line and page[-1] == "</tr>":
            page.append("</table>")
        elif line.startswith("##"):
            page.append("<h2>Checkpoints</h2>")
        else:
            page.append("<p>" + html.escape(line) + "</p>")
    page = "".join(page)
    result = dict(
        runs=runs,
        html=page,
        first_difference=first,
        passed=first is None and all(r["outcome"] == "passed" for r in runs),
        junit=ET.tostring(suite, encoding="unicode"),
        markdown="\n".join(md),
    )
    if har is not None:
        result["network"] = safe_har(har, reports)
    return result


def review(args, platform):
    require(isinstance(args, dict), "Expected request object")
    op = args.get("operation")
    allowed = {
        "maestro": {"source"},
        "portable": {"plan", "bindings"},
        "matrix": {"plan"},
        "evidence": {"reports", "har"},
        "network": {"har"},
    }
    require(
        isinstance(op, str) and op in allowed and set(args) <= allowed[op] | {"operation"},
        "Expected maestro, portable, matrix, network or evidence with matching fields",
    )
    if op == "portable":
        return portable(args.get("plan"), args.get("bindings", {}), platform)
    if op == "maestro":
        return dict(plan=load_maestro(args.get("source")), review_required=True)
    if op == "network":
        return safe_har(args.get("har"))
    if op == "evidence":
        return evidence(args.get("reports"), args.get("har"))
    if op == "matrix":
        plans = args.get("plan")
        require(isinstance(plans, dict), "Expected plan")
        matrix = {p: platform_plan(plans, p) for p in ("android", "ios")}
        require(
            all("target" in s or "relative" in s for s in matrix["ios"]["steps"]),
            "Bind recorded taps and convert swipes before cross-platform replay",
        )
        return matrix
    raise ValueError("Choose maestro, network, evidence or matrix")


def resolve(step, find, guard):
    """Recheck a stable, unique match before dispatch. Never retry input."""
    import time

    end = time.monotonic() + step.get("wait_ms", 10000) / 1000
    previous = None
    while time.monotonic() < end:
        guard()
        point = find(step["target"], end)
        guard()
        if point and point == previous and time.monotonic() <= end:
            return point
        previous = point
        time.sleep(0.08)
    raise ValueError("Target absent or unstable. No input sent")


def portable(plan, bindings, platform):
    """Upgrade a recording only with explicitly reviewed tap targets."""
    require(isinstance(bindings, dict), "Provide targets keyed by one-based step number")
    platform_plan(plan, platform)
    steps = []
    used = set()
    for index, raw in enumerate(plan["steps"], 1):
        step = dict(raw)
        key = str(index)
        if key in bindings:
            require(step["action"] == "tap", "Only taps take bindings")
            used.add(key)
            step = {k: v for k, v in step.items() if k not in ("x", "y", "width", "height")}
            step["target"] = bindings[key]
        elif step["action"] == "swipe" and "relative" not in step:
            coords = []
            for k in ("x", "y", "end_x", "end_y"):
                size = step.get("width" if k.endswith("x") else "height")
                v = step.pop(k, None)
                require(
                    type(size) is int and type(v) is int and 0 <= v < size and size > 1,
                    "Expected recorded coordinates",
                )
                coords.append(v / (size - 1))
            del step["width"], step["height"]
            step["relative"] = coords
        elif step["action"] == "tap" and "target" not in step:
            raise ValueError(f"Review target for tap {index}")
        steps.append(step)
    require(used == bindings.keys(), "Unknown tap index")
    result = dict(plan, steps=steps)
    platform_plan(result, platform)
    return dict(plan=result, review_required=True)


def offline(argv, platform):
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Offline case review. No device access.")
    parser.add_argument("request", type=Path)
    parser.add_argument("--export", type=Path, help="New directory for sanitized evidence")
    args = parser.parse_args(argv)
    with args.request.open("rb") as f:
        data = f.read(4194305)
    require(len(data) <= 4194304, "Request exceeds 4 MiB")
    result = review(json.loads(data), platform)
    if args.export:
        require("junit" in result, "Export requires evidence")
        args.export.mkdir(mode=0o700)
        for key, name in (
            ("junit", "junit.xml"),
            ("markdown", "report.md"),
            ("html", "report.html"),
        ):
            with (args.export / name).open("x", encoding="utf-8") as f:
                f.write(result[key])
    print(json.dumps(result, ensure_ascii=False))
    if result.get("passed") is False:
        raise SystemExit(2)
