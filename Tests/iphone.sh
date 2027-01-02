#!/bin/bash
# One disposable simulator. Never boot or erase an existing device.
set -euo pipefail
cd "$(dirname "$0")/.."
# Prefer the latest installed Xcode 26 on the macOS 15 image without a global switch.
if [[ "${GITHUB_ACTIONS:-}" == true && "$(sw_vers -productVersion)" == 15.* ]]; then
  for x in /Applications/Xcode_26*.app; do
    if [[ -x "$x/Contents/Developer/usr/bin/xcodebuild" ]]; then
      export DEVELOPER_DIR="$x/Contents/Developer"
    fi
  done
fi
if ! xcrun --find simctl >/dev/null 2>&1; then
  for x in /Applications/Xcode*.app; do
    if [[ -x "$x/Contents/Developer/usr/bin/xcodebuild" ]]; then
      export DEVELOPER_DIR="$x/Contents/Developer"
      break
    fi
  done
fi
if ! xcrun --find simctl >/dev/null 2>&1; then
  echo 'Full Xcode required. Open Xcode once, then install an iOS runtime in Settings > Components.' >&2
  exit 2
fi
xcodebuild -version
for port in 8100 9100; do
  if lsof -nP -iTCP:$port -sTCP:LISTEN; then
    echo "Port $port occupied. Leaving existing WDA untouched." >&2
    exit 2
  fi
done
mkdir -p build
work=$(mktemp -d "$PWD/build/phone.XXXXXX")
udid=""
wda=""
cleanup() {
  if [[ -n "$wda" ]]; then kill "$wda" 2>/dev/null || true; fi
  if [[ -n "$udid" ]]; then
    xcrun simctl shutdown "$udid" >/dev/null 2>&1 || true
    xcrun simctl delete "$udid"
  fi
  case "$work" in "$PWD"/build/phone.??????) rm -rf "$work";; esac
}
trap cleanup EXIT
trap 'exit 130' INT TERM
xcrun simctl list runtimes -j >"$work/runtimes.json"
selection=$(python3 - "$work/runtimes.json" <<'PY'
import json,sys
available=[r for r in json.load(open(sys.argv[1]))['runtimes']
           if r['isAvailable'] and '.iOS-' in r['identifier'] and int(r['version'].split('.')[0])>=16]
if not available:
    sys.exit("Install an iOS simulator runtime with xcodebuild -downloadPlatform iOS")
r=max(available,key=lambda x:tuple(map(int,x['version'].split('.'))))
models=[m for m in r.get('supportedDeviceTypes',[]) if m['name'].startswith('iPhone')]
model=next((m for m in models if m['name']=='iPhone 14'),models[0] if models else None)
print(r['identifier'],model['identifier'] if model else 'com.apple.CoreSimulator.SimDeviceType.iPhone-14')
PY
)
read -r runtime model <<<"$selection"
echo "Building desktop app"
bash build.sh >build/desktop.log 2>&1 || { tail -40 build/desktop.log; exit 1; }
echo "Creating $model on $runtime"
udid=$(xcrun simctl create "Mirror CI $$" "$model" "$runtime")
echo "Booting temporary simulator"
xcrun simctl boot "$udid"
python3 - "$udid" <<'PY'
from subprocess import Popen, TimeoutExpired
from pathlib import Path
import sys
log=Path("build/boot.log")
with log.open("w") as out:
    process=Popen(["xcrun","simctl","bootstatus",sys.argv[1],"-b"],stdout=out,stderr=out)
    for _ in range(20):
        try:
            code=process.wait(timeout=30)
            if code:
                raise SystemExit(log.read_text()[-600:])
            break
        except TimeoutExpired:
            print(log.read_text()[-240:] or "Waiting for SpringBoard",flush=True)
    else:
        process.terminate()
        raise SystemExit("Simulator did not finish booting in ten minutes")
PY
echo "Compiling and installing the UIKit fixture"
app="$work/MirrorFixture.app"
mkdir "$app"
cp Tests/iPhone/Info.plist "$app/"
xcrun --sdk iphonesimulator clang -target "$(uname -m)-apple-ios16.0-simulator" \
  -isysroot "$(xcrun --sdk iphonesimulator --show-sdk-path)" -fobjc-arc \
  -framework UIKit -framework CoreGraphics -framework Foundation Tests/iPhone/main.m -o "$app/MirrorFixture"
codesign --force --sign - "$app"
xcrun simctl install "$udid" "$app"
tar -xzf build/wda.tgz -C "$work"
echo "Building WDA and waiting for its status endpoint"
xcodebuild -project "$work/package/WebDriverAgent.xcodeproj" -scheme WebDriverAgentRunner \
  -destination "platform=iOS Simulator,id=$udid" -derivedDataPath "$work/DerivedData" \
  USE_IP=127.0.0.1 USE_PORT=8100 MJPEG_SERVER_PORT=9100 \
  GCC_TREAT_WARNINGS_AS_ERRORS=NO COMPILER_INDEX_STORE_ENABLE=NO \
  -parallel-testing-enabled NO test >build/wda.log 2>&1 &
wda=$!
for i in {1..180}; do
  if curl -fsS --max-time 3 http://127.0.0.1:8100/status >"$work/status.json" 2>/dev/null && grep -q '"ready"' "$work/status.json"; then
    echo "WDA ready"
    break
  fi
  if ! kill -0 "$wda" 2>/dev/null || [[ $i == 180 ]]; then
    grep -E 'error:|failed|Error' build/wda.log | tail -12 || true
    tail -12 build/wda.log
    exit 1
  fi
  sleep 2
done
xcrun simctl launch "$udid" io.github.soloong.mirrorfixture
# Wait until XCTest can see the fixture, not just its launch process.
curl --fail --silent --show-error --retry 2 --max-time 45 \
  http://127.0.0.1:8100/wda/activeAppInfo > "$work/active.json"
secondary="$work/MirrorSecondary.app"
ditto "$app" "$secondary"
plutil -replace CFBundleIdentifier -string io.github.soloong.mirrorfixture.secondary "$secondary/Info.plist"
plutil -remove CFBundleURLTypes "$secondary/Info.plist"
codesign --force --sign - "$secondary"
MIRROR_TEMP_FIXTURE="$secondary" python3 -u Tests/phone.py "$udid" "$runtime" || {
  grep -Ei 'Cannot init screenshots|screenshot capture failed' build/wda.log | tail -5 | cut -c1-200 || true
  exit 1
}
