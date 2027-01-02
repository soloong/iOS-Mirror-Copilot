"""Exercise each package launcher from a path with spaces, without a device."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

with tempfile.TemporaryDirectory(prefix="Mirror test ") as tmp:
    root = Path(tmp)
    for name in ("Mirror Copilot.cmd", "Mirror Copilot.desktop", "launch.pyw", "Start.sh", "Start.cmd"):
        shutil.copy2(Path("portable") / name, root / name)
    marker = root / "launched"
    (root / "desktop.py").write_text("from pathlib import Path\nPath('launched').touch()\n")
    if sys.platform == "win32":
        subprocess.run(["cmd","/c","mklink","/J",str(root / "python"),sys.base_prefix],check=True)
        subprocess.run(["cmd","/c","call","Mirror Copilot.cmd"], cwd=root, check=True)
    else:
        # Use the installed GLib desktop handler so %k resolves to a file, not a stream.
        import ctypes
        import ctypes.util
        gio = ctypes.CDLL(ctypes.util.find_library("gio-2.0"))
        gio.g_desktop_app_info_new_from_filename.restype = ctypes.c_void_p
        info = gio.g_desktop_app_info_new_from_filename(os.fsencode(root / "Mirror Copilot.desktop"))
        assert info and gio.g_app_info_launch(ctypes.c_void_p(info),None,None,None)
    for _ in range(100):
        if marker.exists():
            break
        time.sleep(.1)
    assert marker.exists(), "Desktop launcher did not run desktop.py"
    marker.unlink()
    subprocess.run(["cmd","/c","Start.cmd"] if os.name=="nt" else ["sh","Start.sh"],cwd=root,check=True)
    assert marker.exists(), "Legacy command failed"
