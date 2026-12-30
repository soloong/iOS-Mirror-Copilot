"""Inspect the signed runner build command with Xcode and USB mocked out."""

import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "build/Mirror Copilot for iOS.app/Contents/Resources/Service"
    ),
)
import device

serial = "00000000-0000000000000000"
with (
    tempfile.TemporaryDirectory() as tmp,
    patch.object(device, "devices", return_value={serial: 1}),
    patch.object(device, "xcode", return_value="/mock"),
    patch("subprocess.Popen") as launch,
):
    device.launch(serial, "TEST123456", Path(tmp))
    command = launch.call_args.args[0]
    assert "USE_IP=127.0.0.1" in command and "DEVELOPMENT_TEAM=TEST123456" in command
    project = Path(command[command.index("-project") + 1])
    assert "io.github.soloong.wda.test123456;" in (project / "project.pbxproj").read_text()
    assert (project / "xcshareddata/xcschemes/WebDriverAgentRunner.xcscheme").is_file()
    assert not (project.parent / "Credentials").exists()
    print("OK: verified embedded archive, runner target and mocked xcodebuild options")
