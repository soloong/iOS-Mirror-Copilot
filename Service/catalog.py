"""Public API. Desktop authority is intentionally absent from the catalog."""

VERSION = "1.1.0"
TOOLS = {}
WRITES = set()
STRING, NUMBER, FLAG = "string", "integer", "boolean"


def tool(name, help_text, required="", control=False, **fields):
    fields["window_id"] = STRING
    properties = {k: {"type": t} for k, t in fields.items()}
    for prop in properties.values():
        if prop["type"] == "array":
            prop["items"] = {"type": "object"}
    TOOLS[name] = dict(
        name="mirror_" + name,
        description=help_text,
        annotations={"readOnlyHint": not control},
        inputSchema=dict(
            type="object",
            properties=properties,
            required=required.split(),
            additionalProperties=False,
        ),
    )
    if control:
        WRITES.add(name)


for name, desc in {
    "capabilities": "Available tools, permissions and current iOS connection",
    "status": "Current screen and mode",
    "windows": "List active windows",
    "devices": "List USB devices",
    "stream_health": "Frame interval and host ingress statistics",
    "diagnose": "Local setup and stream diagnostics",
    "ocr": "Read visible text with original screen pixel boxes",
    "inspect": "Read OCR and stream status",
}.items():
    tool(name, desc)
tool("speed_status", "Automation only. Get desktop proxy status and run_id.", "", True)
tool("speed_set", "Change authorized proxy rates in kbps (0 unlimited), new connection delay 0–5000 ms, duration 5–900 s.",
     "run_id down_kbps up_kbps delay_ms seconds", True, run_id=STRING, down_kbps=NUMBER, up_kbps=NUMBER, delay_ms=NUMBER, seconds=NUMBER)
tool("speed_release", "Remove shaping, keep forwarding until the grant expires.", "run_id", True, run_id=STRING)
tool("speed_stop", "Stop after restoring the client proxy.", "run_id", True, run_id=STRING)
tool("screenshot", "Current mirrored frame", mode=STRING)
tool("ui_state", "Read iOS accessibility elements", contains=STRING)
tool("find_text", "Find text in current frame", "text", text=STRING, exact=FLAG)
tool(
    "wait_text",
    "Wait for OCR match",
    "text",
    text=STRING,
    exact=FLAG,
    timeout_ms=NUMBER,
)
tool(
    "wait_visual",
    'Check conditions such as {"ocr":"OK"} or {"ui":"OK"}',
    "conditions",
    conditions="array",
    mode=STRING,
    timeout_ms=NUMBER,
    interval_ms=NUMBER,
)
tool(
    "case_lab",
    "Offline review only. Import Maestro, preview matrix, summarize HAR or compare reports",
    "operation",
    operation=STRING,
    bindings="object",
    source=STRING,
    plan="object",
    reports="array",
    har="object",
)
tool("run_case", "Read-only visual assertion steps", "steps", steps="array", title=STRING)
coords = dict(x=NUMBER, y=NUMBER, width=NUMBER, height=NUMBER, duration_ms=NUMBER)
tool("tap", "Tap frame pixels. Requires Automation", "x y", True, **coords)
tool(
    "swipe",
    "Drag between frame pixels",
    "x y end_x end_y",
    True,
    **coords,
    end_x=NUMBER,
    end_y=NUMBER,
)
tool(
    "send_text",
    "Type into focused field. Do not send secrets",
    "text",
    True,
    text=STRING,
)
tool(
    "click_text",
    "Tap one confident exact OCR result",
    "text",
    True,
    text=STRING,
    verify_text=STRING,
    timeout_ms=NUMBER,
)
tool(
    "case_record_start",
    "Record successful gestures. Opt in with semantic=true for unique button targets",
    "package",
    True,
    package=STRING,
    semantic=FLAG,
)
tool("case_record_stop", "Return plan for review", "", True)
tool(
    "regression_start",
    "Approved plan of tap/swipe actions with optional expect conditions",
    "plan confirm",
    True,
    plan="object",
    rounds=NUMBER,
    metrics=FLAG,
    matrix=FLAG,
    video=FLAG,
    confirm=FLAG,
    baseline="object",
)
tool(
    "regression_compare",
    "Compare response measurements for identical plans",
    "baselines",
    baselines="array",
)
tool(
    "runtime",
    "Foreground process and stream statistics",
    "package",
    True,
    package=STRING,
)
tool(
    "profile_start",
    "Sample WDA and stream health. Archive and Time Profiler require separate desktop approval",
    "package",
    True,
    package=STRING,
    seconds=NUMBER,
    interval_s=NUMBER,
    trace_seconds=NUMBER,
    archive=FLAG,
)
tool(
    "profile_report",
    "Get a JSON or HTML run report",
    "run_id",
    True,
    run_id=STRING,
    format=STRING,
)
for action in ["status", "stop"]:
    tool("profile_" + action, "Regression run " + action, "run_id", True, run_id=STRING)


region = {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4}
TOOLS["ocr"]["inputSchema"]["properties"]["region"] = region
vision_fields = dict(region="array", tolerance=NUMBER)
ref_fields = dict(**vision_fields, baseline_id=NUMBER, capture_id=NUMBER)
tool(
    "find_color",
    "Count #RRGGBB pixels, region [x,y,width,height]",
    "color",
    color=STRING,
    min_pixels=NUMBER,
    **vision_fields,
)
tool(
    "find_image",
    "Locate a template [x,y,w,h] from an observe baseline or history frame",
    "template",
    template="array",
    **ref_fields,
)
tool(
    "compare",
    "Compare pixels to a baseline or history frame",
    max_pixels=NUMBER,
    **ref_fields,
)
tool(
    "observe",
    "mode baseline, compare, change or stable",
    mode=STRING,
    timeout_ms=NUMBER,
    stable_ms=NUMBER,
    max_pixels=NUMBER,
    **ref_fields,
)
tool(
    "response",
    "Wait for next visual change and measure host elapsed time",
    timeout_ms=NUMBER,
    max_pixels=NUMBER,
    **vision_fields,
)
tool(
    "timeline",
    "Desktop opt-in recent frames and gestures. Pass capture_id and ocr to inspect text",
    capture_id=NUMBER,
    ocr=FLAG,
)
tool(
    "act_and_verify",
    "action {action: tap/swipe/click_text,...}, expect {conditions:[...]} or {mode:change/stable}. Do not retry on uncertain send",
    "action expect",
    True,
    action="object",
    expect="object",
)
tool(
    "sequence",
    "Execute a confirmed package-scoped plan asynchronously; use profile_status",
    "package steps confirm",
    True,
    package=STRING,
    steps="array",
    confirm=FLAG,
    title=STRING,
)
for item in TOOLS.values():
    fields = item["inputSchema"]["properties"]
    for key in ("region", "template"):
        if key in fields:
            fields[key] = region

for op in ("simulate_location", "simulate_notification"):
    tool(
        op,
        "Bound simulator and single-use desktop approval. value: lat,lon or clear for location, plain alert for notification",
        "package value confirm",
        True,
        package=STRING,
        value=STRING,
        confirm=FLAG,
    )
tool("simulators", "List installed iOS simulators")
for op in ("start_app", "stop_app", "install_app", "uninstall_app"):
    tool(
        op,
        "Bound simulator only. Install/removal additionally require desktop review",
        "package confirm",
        True,
        package=STRING,
        confirm=FLAG,
    )
tool(
    "launch_link",
    "Open a URL on the approved simulator",
    "url confirm",
    True,
    url=STRING,
    confirm=FLAG,
)
tool(
    "read_log",
    "Last 10 seconds for foreground simulator process; requires archival",
    "package",
    True,
    package=STRING,
)
tool(
    "crash_reports",
    "Recent matching simulator crash summaries; requires archival",
    "package",
    True,
    package=STRING,
)
tool(
    "video_start",
    "Record approved simulator screen for 1-120 seconds; requires archival",
    "",
    True,
    seconds=NUMBER,
)
tool("video_stop", "Finalize current video", "", True)


def validate(name, args):
    schema = TOOLS[name]["inputSchema"]
    types = {
        "integer": int,
        "boolean": bool,
        "array": list,
        "string": str,
        "object": dict,
    }
    if not isinstance(args, dict) or set(schema["required"]) - args.keys():
        raise ValueError("Missing parameters: " + str(schema["required"]))
    for key, value in args.items():
        field = schema["properties"].get(key)
        if not field or type(value) is not types[field["type"]]:
            raise ValueError("Invalid parameter " + key)
        limit = 32000 if name == "case_lab" and key == "source" else 4096
        if isinstance(value, str) and not 1 <= len(value) <= limit:
            raise ValueError("Invalid string length")
    import re

    if not re.fullmatch("main|w[0-9a-f]{8}", args.get("window_id", "main")):
        raise ValueError("Unknown window")
    if not 0 <= args.get("duration_ms", 0) <= 5000:
        raise ValueError("Invalid duration")
    for key in ("region", "template"):
        if key in args:
            from vision import rectangle

            rectangle(args[key])
    if (
        not 0 <= args.get("tolerance", 0) <= 255
        or args.get("min_pixels", 1) < 1
        or args.get("max_pixels", 0) < 0
    ):
        raise ValueError("Invalid pixel threshold")
    return {k: v for k, v in args.items() if k != "window_id"}
