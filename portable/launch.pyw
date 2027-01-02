"""Windows desktop entry. Keep command-line diagnostics in Start.cmd."""
import ctypes
from pathlib import Path
import runpy
import sys

root = Path(__file__).resolve().parent
sys.argv = [str(root / "desktop.py")]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except (Exception, SystemExit) as error:
    if isinstance(error, SystemExit) and error.code in (None, 0):
        raise
    ctypes.windll.user32.MessageBoxW(None, str(error) + "\nRun Start.cmd for details.", "Mirror Copilot", 16)
    raise SystemExit(1)
