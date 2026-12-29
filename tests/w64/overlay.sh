#!/bin/bash
# C:\daisy in two layers (w64/overlay.c), on this Mac (arm64): the runtime's own sources with tests/w64/overlay.c, on the
# files of an app that cannot be written, once more on what that run left (a second start), and on a plain folder.
cd "$(dirname "$0")/../.." || exit 1; R=$PWD; O=$(mktemp -d "${TMPDIR:-/tmp}/daisy-overlay64.XXXXXX"); O=$(cd "$O" && pwd -P); trap 'chmod -R u+w "$O"; rm -rf "$O"' EXIT; export O; mkdir "$O/o"
ls w64/*.c w64/*.m tests/w64/overlay.c | grep -v -E 'w64/(steam64|managed)\.' | xargs -P "$(sysctl -n hw.ncpu)" -I{} sh -c 'clang -target arm64-apple-macos13 -O1 -g -Wno-everything -Werror=implicit-function-declaration -Iw64 -I. -Iruntime/arm64 -c {} -o "$O/o/$(echo {} | tr / _).o"' || exit 1
clang -target arm64-apple-macos13 -o "$O/t" "$O"/o/*.o $(for f in Cocoa Metal QuartzCore IOSurface OpenGL AudioToolbox CoreAudio GameController Security; do echo -framework $f; done) || exit 1
files() { mkdir -p "$1/sub/deep" "$1/sub/only" "$1/sub/ro" "$1/empty" "$1/tree/in"; cd "$1"
    printf base-a > a.txt; printf base-b > b.txt; printf base-c > c.txt; printf base-race > race.txt; printf base-r > ren.txt; printf base-p > rep.txt; printf base-e > end.txt; printf '[S]\nk=base\nl=other\n' > set.ini; printf base-d > sub/deep/d.txt
    printf base-o > sub/only/o.txt; printf base-x > sub/ro/x.txt; printf base-y > sub/ro/y2.txt; printf base-g > sub/ro/gone.txt; printf base-l > sub/log.txt; printf base-t1 > tree/in/t1.txt; printf base-t2 > tree/t2.txt; cd "$R"; }
sum() { (cd "$1" && find . -exec stat -f '%N %z %m %p' {} + | sort; find . -type f -exec shasum {} + | sort) | shasum; }
PATH=/usr/bin:/bin:/usr/sbin; rc=0
files "$O/plain"; W64_ROOT="$O/plain" "$O/t" || rc=1
files "$O/base"; chmod -R a-w "$O/base"; mkdir "$O/root"; s=$(sum "$O/base")
W64_ROOT="$O/root" W64_BASE="$O/base" "$O/t" || rc=1
SECOND=1 W64_ROOT="$O/root" W64_BASE="$O/base" "$O/t" || rc=1
[ "$s" = "$(sum "$O/base")" ] && echo "the app's files are unchanged" || { echo "FAIL the app's files changed"; rc=1; }
find "$O/root" -name '*.daisy-*' ! -name .daisy-deleted | grep -q . && { echo "FAIL a temporary copy was left"; rc=1; }
cat "$O/root/.daisy-deleted"; exit $rc
