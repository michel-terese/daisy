#!/bin/bash
# Windows, controls and text as 32-bit programs get them (tests/gui32/gui.m), on this Mac: prints "gui32: N checks, 0 failed".
cd "$(dirname "$0")/../.." || exit 1; O=$(mktemp -d "${TMPDIR:-/tmp}/daisy-gui32.XXXXXX"); trap 'rm -rf "$O"' EXIT
grep -v w32heap runtime/gui32_font.m | sed 's|"../w64/|"w64/|' > "$O/font.m"
clang -target arm64-apple-macos13 -O1 -g -w -I. -Iruntime -Wl,-undefined,dynamic_lookup -framework Cocoa -framework QuartzCore -framework CoreText -framework Carbon -o "$O/t" tests/gui32/gui.m "$O/font.m" || exit 1
perl -e 'alarm 60; exec @ARGV' "$O/t" 2> "$O/log"; rc=$?; [ $rc = 0 ] || tail -5 "$O/log"; exit $rc
