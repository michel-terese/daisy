#!/bin/sh
# Builds tests/d3d9/msaa.m with the Direct3D 9 runtime and the shader tool, and runs it: with antialiasing, with it turned
# off (PE2_NO_MSAA) and with a program that asks for none; the last two must draw the same picture.
cd "$(dirname "$0")/../.." || exit 1; T=$(mktemp -d "${TMPDIR:-/tmp}/msaa.XXXXXX"); trap 'rm -rf "$T"' EXIT; R=${1:-runtime}
mkdir -p "$T/src/d9" "$T/Contents/Helpers"; cp "$R"/*.h "$R"/d3d9_*.[mc] "$T/src/d9/"; cp w64/d9compat.h "$T/src/"
clang -w -O1 -DDAISY_W64 -DDAISY_BUILDER -Iruntime -framework Foundation -o "$T/Contents/Helpers/shtool" tools/shtool.c runtime/d3d9_ff.c runtime/d3d9_shader.c || exit 1
clang -w -O1 -g -DDAISY_W64 -I"$T/src" -I"$T/src/d9" -framework Cocoa -framework Metal -framework QuartzCore -framework ImageIO -framework CoreServices -Wl,-U,_pe2_layer_trace -Wl,-U,_pe2_present_surface -o "$T/msaa" tests/d3d9/msaa.m "$T"/src/d9/d3d9_*.m "$T"/src/d9/d3d9_*.c || exit 1
mkdir "$T/learn"; export PE2_LEARN_DIR="$T/learn" MTL_DEBUG_LAYER=1; f=0
"$T/msaa" 2>"$T/err" || f=1; grep -v "^d3d: \(Metal device\|CreateDevice\|Reset\|shader library\|[0-9]*x antialiasing\|present \)" "$T/err" | head -20
a=$(PE2_NO_MSAA=1 "$T/msaa" off 2>/dev/null) || f=1; b=$("$T/msaa" none 2>/dev/null) || f=1; echo "$a" | grep -v "^ok"; echo "$b" | grep -v "^ok"
PE2_AA_TARGETS=36:4 "$T/msaa" target 2>"$T/err" || f=1; grep "failed\|rror" "$T/err" | head; "$T/msaa" plain 2>/dev/null || f=1
PE2_AA_TARGETS=36:4:2 "$T/msaa" target 2>"$T/err" || f=1; grep "failed\|rror" "$T/err" | head
for z in 2:4 2 2:4:4 2:4:4:0.7; do PE2_BACKBUFFER=$z "$T/msaa" none 2>"$T/err" || f=1; grep "failed\|rror" "$T/err" | head; done
[ -n "$b" ] && [ "$(echo "$a" | grep picture)" = "$(echo "$b" | grep picture)" ] || { echo "FAIL turned off, the picture is another one"; f=1; }
exit $f
