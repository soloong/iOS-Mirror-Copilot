#!/bin/bash
set -eu
cd "$(dirname "$0")"
app="build/Mirror Copilot for iOS.app/Contents"
mkdir -p "$app/MacOS"
cat >"$app/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>ios-copilot</string>
<key>CFBundleIdentifier</key><string>io.github.soloong.iosmirrorcopilot</string>
<key>CFBundleShortVersionString</key><string>1.0.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>CFBundlePackageType</key><string>APPL</string>
</dict></plist>
PLIST
swiftc -O -swift-version 5 Sources/*.swift -o "$app/MacOS/ios-copilot"
r="$app/Resources"
mkdir -p "$r/Service"
cp LICENSE THIRD_PARTY.md "$r/"
cp Service/*.py "$r/Service/"
fetch() {
  if [ ! -f "$1" ]; then
    curl --fail --retry 3 -L "$2" -o "$1.tmp"
    mv "$1.tmp" "$1"
  fi
}
arch=$(uname -m)
case "$arch" in
  arm64) cpu=aarch64; sha=7b8d00b751db21cea87dc551a8f8165147c5fbc5251d5537d7e5497dde00a219 ;;
  x86_64) cpu=x86_64; sha=f12e0504397683d6be0745ffd4c39ef45a455cec169adf35c628840d06133773 ;;
  *) exit 1 ;;
esac
archive="build/python-$arch.tar.gz"
fetch "$archive" "https://github.com/astral-sh/python-build-standalone/releases/download/20261021/cpython-3.12.15%2B20261021-$cpu-apple-darwin-install_only_stripped.tar.gz"
echo "$sha  $archive" | shasum -a 256 -c -
fetch build/wda.tgz https://registry.npmjs.org/appium-webdriveragent/-/appium-webdriveragent-17.8.0.tgz
test "$(openssl dgst -sha512 -binary build/wda.tgz|openssl base64 -A)" = 'vzbyaB2DucdhfSp/kaZYnO5K7JhyUIv7SMqc7nTe1vKzpR/ExPrkZ2erW6t0NVW1/TM8bajo3SjEFolqooJB3Q=='
cp build/wda.tgz "$r/Service/"
tar xOf build/wda.tgz package/LICENSE > "$r/WDA-LICENSE"
if [ ! -e "$r/python/bin/python3" ]; then
  tar xzf "$archive" -C "$r"
  find "$r/python" -type f \( -name '*.so' -o -name '*.dylib' -o -name 'python3.12' \) -exec codesign --force --sign - {} \;
fi
codesign --force --sign - "$app/.."
codesign --verify --deep --strict "$app/.."
ln -sf "Mirror Copilot for iOS.app/Contents/MacOS/ios-copilot" build/ios-copilot
