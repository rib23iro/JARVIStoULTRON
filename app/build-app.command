#!/bin/zsh
# Double-click this file to build the Ultron app again, for example after moving the Ultron folder.
# It ends up in the Applications folder inside your home folder.
set -e
hier="${0:A:h}"
map="${1:-${hier:h}}"                                  # Ultron folder the app belongs to
doel="${2:-$HOME/Applications/Ultron.app}"
id="${3:-local.ultron.app}"

command -v swiftc >/dev/null || { echo "Apple's free tools are missing. Run this first: xcode-select --install"; exit 1; }
if pgrep -f "$doel/Contents/MacOS/Ultron" >/dev/null; then echo "Quit Ultron first (Command + Q), then try again."; exit 1; fi

echo "Building the Ultron app..."
werk=$(mktemp -d)
trap 'rm -rf "$werk"' EXIT
nieuw="$werk/Ultron.app/Contents"
mkdir -p "$nieuw/MacOS" "$nieuw/Resources" "$werk/icoon.iconset"
swiftc -O -swift-version 5 "$hier/Ultron.swift" -o "$nieuw/MacOS/Ultron"
swiftc -swift-version 5 "$hier/icoon.swift" -o "$werk/icoon"
for m in 16 32 128 256 512; do
  "$werk/icoon" $m "$werk/icoon.iconset/icon_${m}x${m}.png" app
  "$werk/icoon" $((m * 2)) "$werk/icoon.iconset/icon_${m}x${m}@2x.png" app
done
iconutil -c icns "$werk/icoon.iconset" -o "$nieuw/Resources/Ultron.icns"

lijst="$nieuw/Info.plist"
plutil -create xml1 "$lijst"
zet() { plutil -insert "$1" "-$2" "$3" "$lijst"; }
zet CFBundleName string Ultron
zet CFBundleExecutable string Ultron
zet CFBundleIdentifier string "$id"
zet CFBundleIconFile string Ultron
zet CFBundlePackageType string APPL
zet CFBundleShortVersionString string 1.0
zet CFBundleVersion string 1
zet LSMinimumSystemVersion string 14.0
zet NSHighResolutionCapable bool true
zet NSMicrophoneUsageDescription string "Ultron listens for \"Hey Ultron\". Sound stays on this Mac and is never saved."
zet NSAppTransportSecurity json '{"NSAllowsLocalNetworking": true}'
zet UltronMap string "$map"
codesign --force --sign - "$werk/Ultron.app"

mkdir -p "${doel:h}"
rm -rf "$doel"
mv "$werk/Ultron.app" "$doel"
echo "Done: $doel"
