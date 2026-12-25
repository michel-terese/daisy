#!/bin/bash
# launcher/build.sh <output>: the launcher of converted games, for both processors and macOS 14 or later. Built with
# DAISY (app/build_app.sh, app/update_app.sh) and copied into each game that has options (app/convert.sh), so that a
# conversion needs no Swift compiler.
set -e; L="$(cd "$(dirname "$0")" && pwd)"; O="$1"; [ -n "$O" ] || { echo "usage: launcher/build.sh <output>" >&2; exit 1; }
T=$(mktemp -d "${TMPDIR:-/tmp}/launcher.XXXXXX"); trap 'rm -rf "$T"' EXIT; P=()
for a in arm64 x86_64; do
    xcrun -sdk macosx swiftc -parse-as-library -O -whole-module-optimization -swift-version 6 -default-isolation MainActor -warnings-as-errors \
        -target "$a-apple-macos14.0" -module-name launcher -file-prefix-map "$L"=launcher "$L"/Logic/*.swift "$L"/Views/*.swift -o "$T/$a" & P+=($!)
done
for p in "${P[@]}"; do wait "$p" || { echo "launcher/build.sh: the launcher did not build" >&2; exit 1; }; done
mkdir -p "$(dirname "$O")"; lipo -create -output "$O" "$T/arm64" "$T/x86_64"; strip -x "$O" 2>/dev/null; codesign -s - -f "$O" 2>/dev/null
