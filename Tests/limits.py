"""Check retention, permission boundaries and failure evidence without a device."""

import json
from pathlib import Path
import sys
from time import monotonic
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Service"))
from catalog import TOOLS, WRITES, validate
from performance import document
from replay import compare
from service import Service
from vision import History, LIMIT

history = History()
chunk = bytes(1024 * 1024)
history.push((0, 0, chunk))
assert not history.frames
history.toggle(True)
for i in range(100):
    history.push((i, i / 60, chunk))
assert history.size == LIMIT and len(history.frames) == 16
for i in range(100, 300):
    history.push((i, i / 60, b"test"))
assert len(history.frames) == 90
history.push((300, 20, b"next"))
assert len(history.frames) == 1
history.record("send_text", {"text": "private"})
assert "private" not in json.dumps(history.timeline({}))
history.toggle(False)
assert not history.frames and not history.actions and not history.size

service = Service()
service.stream = Mock()
service.stream.closed = False
service.stream.health.return_value = {"age_ms": 12}
service.manual = True
for name in (
    "video_start",
    "video_stop",
    "sequence",
    "read_log",
    "crash_reports",
    "act_and_verify",
    "install_app",
    "stop_app",
    "start_app",
    "uninstall_app",
    "launch_link",
):
    assert name in WRITES
    schema = TOOLS[name]["inputSchema"]
    values = {"string": "demo", "boolean": True, "object": {}, "array": []}
    args = {k: values[schema["properties"][k]["type"]] for k in schema["required"]}
    try:
        service.call(name, args)
    except PermissionError:
        continue
    raise AssertionError(name)

# Losing the grant during simctl must fail the call, even if simctl returned
# successfully. The consumed approval cannot be reused after re-enabling.
service.manual = False
service.expiry = monotonic() + 900
service.simulator = "fixture"
opts = dict(package="test.secondary", confirm=True)
service.admin(dict(cmd="approve_app", name="uninstall_app", package=opts["package"]))


def revoke_during_operation(*args):
    service.revoke()
    return ""


with patch("simulator.simctl", side_effect=revoke_during_operation) as dispatch:
    try:
        service.call("uninstall_app", opts)
    except PermissionError as exc:
        assert "Enable Automation" in str(exc)
    else:
        raise AssertionError("Revoked operation returned success")
    assert service.approved is None and service.simulator is None
    service.expiry = monotonic() + 900
    service.simulator = "fixture"
    try:
        service.call("uninstall_app", opts)
    except PermissionError as exc:
        assert "Approve this operation" in str(exc)
    else:
        raise AssertionError("Reused a stale app approval")
    dispatch.assert_called_once_with("uninstall", "fixture", opts["package"])
service.revoke()

for invalid in ({"region": [0, 0, -1, 1]}, {"region": [0, 0, True, 10]}, {"window_id": "../main"}):
    try:
        validate("ocr", invalid)
    except ValueError:
        continue
    raise AssertionError(invalid)

a = dict(case="a", rounds=2, device="d", response_ms=200, cpu_percent=5, rss_kib=35000)
b = dict(a, response_ms=360, rss_kib=45000)
result = compare([a, b])["comparisons"][0]
assert result["verdict"] == "regression" and result["metrics"]["rss_kib"]["delta"] == 10000
assert "<script>" not in document(dict(title="<script>"))
print("PASS retention, negative authorization, invalid inputs, metric deltas and HTML escaping")
