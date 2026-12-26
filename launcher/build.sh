#!/bin/bash
# launcher/build.sh <output>: the launcher of converted programs, for macOS 14 or later and this Mac's processor. As in
# app/convert.sh, DAISY_ARCH overrides it: arm64, x86_64, or universal (a DAISY made for other Macs too). Built with DAISY
# (app/build_app.sh, app/update_app.sh) and copied into each program that has options (app/convert.sh), so that a
# conversion needs no Swift compiler.
set -e; L="$(cd "$(dirname "$0")" && pwd)"; O="$1"; [ -n "$O" ] || { echo "usage: launcher/build.sh <output>" >&2; exit 1; }
T=$(mktemp -d "${TMPDIR:-/tmp}/launcher.XXXXXX"); trap 'rm -rf "$T"' EXIT; P=()
case "${DAISY_ARCH:-$([ "$(/usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ] && echo arm64 || echo x86_64)}" in
    universal) A=(arm64 x86_64);; arm64) A=(arm64);; x86_64) A=(x86_64);;
    *) echo "launcher/build.sh: DAISY_ARCH is arm64, x86_64 or universal" >&2; exit 1;;
esac
for a in "${A[@]}"; do
    xcrun -sdk macosx swiftc -parse-as-library -O -whole-module-optimization -swift-version 6 -default-isolation MainActor -warnings-as-errors \
        -target "$a-apple-macos14.0" -module-name launcher -file-prefix-map "$L"=launcher "$L"/Logic/*.swift "$L"/Views/*.swift -o "$T/$a" & P+=($!)
done
for p in "${P[@]}"; do wait "$p" || { echo "launcher/build.sh: the launcher did not build" >&2; exit 1; }; done
mkdir -p "$(dirname "$O")"; lipo -create -output "$O" "${A[@]/#/$T/}"; strip -x "$O" 2>/dev/null; codesign -s - -f "$O" 2>/dev/null
