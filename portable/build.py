"""Build the standalone viewer from allowlisted files and a pinned CPython runtime."""
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
from runtime import stage

root = Path(__file__).resolve().parents[1]
target = sys.argv[1]
key = {"windows-x64": "pc-windows-msvc", "linux-x64": "unknown-linux-gnu"}[target]
folder = "Mirror-Copilot-for-iOS-" + target
out = root / "build" / (folder + ".zip")
out.parent.mkdir(exist_ok=True)
files = ["desktop.py", "viewer.html", "README.md"]
files += ["Start.cmd", "Mirror Copilot.cmd", "launch.pyw"] if target == "windows-x64" else ["Start.sh", "Mirror Copilot.desktop"]
with tempfile.TemporaryDirectory() as temp:
    runtime = Path(temp) / "python"
    stage(key, runtime)
    with ZipFile(out, "w", ZIP_DEFLATED) as z:
        for name in files:
            z.write(root / "portable" / name, folder + "/" + name)
        for name in ("LICENSE", "THIRD_PARTY.md", "Service/device.py"):
            z.write(root / name, folder + "/" + name)
        for path in runtime.rglob("*"):
            if path.is_file():
                z.write(path, folder + "/python/" + path.relative_to(runtime).as_posix())
with ZipFile(out) as z:
    if z.testzip():
        raise ValueError("Corrupt ZIP")
    assert z.getinfo(folder + ("/python/pythonw.exe" if target == "windows-x64" else "/python/bin/python3"))
print(out)
