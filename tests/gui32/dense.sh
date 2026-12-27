#!/bin/bash
# Text at a Retina screen's density (tests/gui32/dense.m): run with it and without; what a program reads must be the same.
cd "$(dirname "$0")/../.." || exit 1; O=$(mktemp -d "${TMPDIR:-/tmp}/daisy-dense.XXXXXX"); trap 'rm -rf "$O"' EXIT
clang -target arm64-apple-macos13 -O1 -g -w -fsanitize=address -I. -Iruntime -Wl,-undefined,dynamic_lookup -framework Cocoa -framework QuartzCore -framework CoreText -o "$O/t" tests/gui32/dense.m || exit 1
r=0; a=$(DAISY_DENSE=1 perl -e 'alarm 60; exec @ARGV' "$O/t" 2> "$O/e1") || r=1; b=$(DAISY_DENSE=0 perl -e 'alarm 60; exec @ARGV' "$O/t" 2> "$O/e0") || r=1
echo "$a" | grep FAIL; echo "$b" | grep FAIL; tail -12 "$O/e1"; tail -3 "$O/e0"
a=$(echo "$a" | grep ^read); b=$(echo "$b" | grep ^read); [ -n "$a" ] && [ "$a" = "$b" ] || { echo "FAIL the program reads other pixels: $a, $b"; r=1; }
[ $r = 0 ] && echo "dense: a program reads the same pixels with and without"; exit $r
