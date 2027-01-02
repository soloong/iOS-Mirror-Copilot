"""Make the same byte-for-byte Lite bundle on a Mac and GitHub Actions."""

import hashlib
import json
import sys
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "Service"))
from catalog import TOOLS, VERSION, WRITES

lite = """capabilities status windows devices stream_health diagnose ocr inspect
screenshot ui_state find_text wait_text wait_visual run_case regression_compare find_color find_image compare observe response timeline simulators""".split()
# Offline case review is read-only, but deliberately outside the published Lite surface.
if set(lite) != TOOLS.keys() - WRITES - {"case_lab"}:
    raise ValueError("Review Lite permissions before updating the bundle")
catalog = dict(version=VERSION, tools=[TOOLS[k] for k in lite])
# Keep the published 1.0.0 archive byte-identical for Registry checksum verification.
if VERSION == "1.0.0":
    catalog["tools"] = [
        {key: value for key, value in tool.items() if key != "annotations"}
        for tool in catalog["tools"]
    ]
base = root / "mcpb"
files = {
    "manifest.json": (base / "manifest.json").read_bytes(),
    "index.cjs": (base / "index.cjs").read_bytes(),
    "catalog.json": json.dumps(catalog, sort_keys=True).encode(),
    "LICENSE": (root / "LICENSE").read_bytes(),
}
if json.loads(files["manifest.json"])["version"] != VERSION:
    raise ValueError("Version mismatch")
output = root / "build" / f"ios-mirror-copilot-{VERSION}.mcpb"
output.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(output, "w") as package:
    for name, data in files.items():
        header = zipfile.ZipInfo(name)
        header.create_system = 3
        header.external_attr = 0o100644 << 16
        package.writestr(header, data)
digest = hashlib.sha256(output.read_bytes()).hexdigest()
print(digest, output.name)
metadata = json.loads((root / "server.json").read_text())
item = metadata["packages"][0]
if (
    metadata["version"] != VERSION
    or item["fileSha256"] != digest
    or not item["identifier"].endswith(f"/v{VERSION}/{output.name}")
):
    sys.exit("Check server.json")
