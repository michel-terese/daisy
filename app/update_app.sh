#!/bin/bash
# app/update_app.sh <DAISY.app>: put this checkout's converter into a DAISY.app that is already built, in place. Enough
# after any change to the runtime, the rewriter, the tools, convert.sh or the app's window: every conversion compiles the
# runtime anew. build_app.sh is needed only for a first build, or when what the app bundles changes.
set -e; H="$(cd "$(dirname "$0")/.." && pwd)"; A="${1%/}"; R="$A/Contents/Resources"
[ -d "$R/kit/runtime" ] && [ -f "$R/convert.sh" ] || { echo "usage: app/update_app.sh <DAISY.app>" >&2; exit 1; }
for d in pe2mac runtime w64 m32 games; do rsync -aL --delete --exclude __pycache__ --exclude '*.pyc' --exclude .DS_Store "$H/$d/" "$R/kit/$d/"; done
rsync -aL --exclude __pycache__ --exclude .DS_Store "$H/linux/" "$R/kit/linux/"   # without --delete: the app's copy also holds lxplug, which build_app.sh builds
rsync -aL --existing --exclude __pycache__ "$H/tools/" "$R/kit/tools/"           # the tools the app has, and those build_app.sh's list has gained
for t in $(sed -n 's/^for t in \(a64thunks\.py .*\); do$/\1/p' "$H/app/build_app.sh"); do cp "$H/tools/$t" "$R/kit/tools/"; done
# the learned scaler of macOS 26, for tpaktex.py
clang -arch arm64 -arch x86_64 -mmacosx-version-min=13.0 -fobjc-arc -O2 -w -Wl,-headerpad_max_install_names -framework Foundation -framework VideoToolbox -framework CoreVideo -framework CoreMedia -o "$R/kit/tools/texup" "$H/tools/texup.m" 2>/dev/null \
    && codesign -s - -f "$R/kit/tools/texup" 2>/dev/null || { rm -f "$R/kit/tools/texup"; echo "NOTE no texup (it needs the macOS 26 SDK): the scenery of Battle vs. Chess stays as it is"; }
rsync -aL --existing "$H/tests/w64/" "$R/kit/tests/w64/"                         # a program's entry (exe_main.c), a plug-in's
clang -arch arm64 -arch x86_64 -mmacosx-version-min=13.0 -O2 -w -Wl,-headerpad_max_install_names -o "$R/kit/sc/bin/conv12" "$H/tools/msc12/conv12.c" \
    -L"$R/kit/sc/lib" -lmetalirconverter -Wl,-rpath,@executable_path/../lib   # Direct3D 12 shaders to Metal
codesign -s - -f "$R/kit/sc/bin/conv12" 2>/dev/null
bash "$H/launcher/build.sh" "$R/kit/launcher/launcher"                           # the window of a converted game that has options
clang -arch x86_64 -arch arm64 -O2 -fobjc-arc -mmacosx-version-min=12.0 -ffile-prefix-map="$H"=. -framework Cocoa -framework WebKit "$H/app/main.m" -o "$A/Contents/MacOS/DAISY"   # as build_app.sh
cp "$H/app/convert.sh" "$H/app/ui.html" "$R/"
codesign -s - -f --deep "$A" 2>/dev/null || { echo "could not sign $A" >&2; exit 1; }
echo "updated $A from $(git -C "$H" rev-parse --abbrev-ref HEAD 2>/dev/null)"
