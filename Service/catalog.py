"""Public API. Desktop authority is intentionally absent from the catalog."""

VERSION = "0.2.0"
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
tool("screenshot", "Current mirrored frame", mode=STRING)
tool("ui_state", "Read iOS accessibility elements", contains=STRING)
tool("find_text", "Find text in current frame", "text", text=STRING, exact=FLAG)
tool("wait_text", "Wait for OCR match", "text", text=STRING, exact=FLAG, timeout_ms=NUMBER)
tool(
    "wait_visual",
    'Check conditions such as {"ocr":"OK"} or {"ui":"OK"}',
    "conditions",
    conditions="array",
    mode=STRING,
    timeout_ms=NUMBER,
    interval_ms=NUMBER,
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
tool("send_text", "Type into focused field. Do not send secrets", "text", True, text=STRING)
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
    "Record successful mirrored gestures for a bundle ID",
    "package",
    True,
    package=STRING,
)
tool("case_record_stop", "Return plan for review", "", True)
tool(
    "regression_start",
    "Approved plan of tap/swipe actions with optional expect conditions",
    "plan confirm",
    True,
    plan="object",
    rounds=NUMBER,
    confirm=FLAG,
    baseline="object",
)
tool(
    "regression_compare",
    "Compare response measurements for identical plans",
    "baselines",
    baselines="array",
)
tool("runtime", "Foreground process and stream statistics", "package", True, package=STRING)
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
    "profile_report", "Get a JSON or HTML run report", "run_id", True, run_id=STRING, format=STRING
)
for action in ["status", "stop"]:
    tool("profile_" + action, "Regression run " + action, "run_id", True, run_id=STRING)


def validate(name, args):
    schema = TOOLS[name]["inputSchema"]
    types = {"integer": int, "boolean": bool, "array": list, "string": str, "object": dict}
    if not isinstance(args, dict) or set(schema["required"]) - args.keys():
        raise ValueError("Missing parameters: " + str(schema["required"]))
    for key, value in args.items():
        field = schema["properties"].get(key)
        if not field or type(value) is not types[field["type"]]:
            raise ValueError("Invalid parameter " + key)
        if isinstance(value, str) and not 1 <= len(value) <= 4096:
            raise ValueError("Invalid string length")
    if args.get("window_id", "main") != "main":
        raise ValueError("Unknown window")
    if not 0 <= args.get("duration_ms", 0) <= 5000:
        raise ValueError("Invalid duration")
    return {k: v for k, v in args.items() if k != "window_id"}
