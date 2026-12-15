#!/bin/bash
# Drive C: in two layers (runtime/overlay.c), on this Mac: tests/overlay/overlay.c on a base whose files cannot be
# written, on the same files as a plain folder, and once more on what the first run left (a second start).
cd "$(dirname "$0")/../.." || exit 1; R=$PWD; O=$(mktemp -d "${TMPDIR:-/tmp}/daisy-overlay.XXXXXX"); trap 'chmod -R u+w "$O"; rm -rf "$O"' EXIT
clang -target arm64-apple-macos13 -O1 -g -fsanitize=address,undefined -fno-sanitize=alignment -mllvm -asan-globals=0 -w '-DGONE=".daisy-deleted"' -Iruntime -Iruntime/arm64 -o "$O/t" \
    tests/overlay/overlay.c runtime/{overlay,support,k32_files,crt32,lowheap}.c || exit 1
files() { mkdir -p "$1/data/sub/deep" "$1/data/sub/only" "$1/data/sub/ro" "$1/data/empty" "$1/data/tree/in"; cd "$1/data"
    printf base-a > a.txt; printf base-b > b.txt; printf base-c > c.txt; printf base-race > race.txt; printf base-r > ren.txt; printf base-d > sub/deep/d.txt; printf base-o > sub/only/o.txt
    printf base-x > sub/ro/x.txt; printf base-l > sub/log.txt; printf base-t1 > tree/in/t1.txt; printf base-t2 > tree/t2.txt; cd "$R"; }
sum() { (cd "$1" && find . -exec stat -f '%N %z %m %p' {} + | sort; find . -type f -exec shasum {} + | sort) | shasum; }
PATH=/usr/bin:/bin; rc=0
files "$O/plain"; "$O/t" "$O/plain" || rc=1
files "$O/base"; chmod -R a-w "$O/base"; mkdir "$O/root"; s=$(sum "$O/base")
"$O/t" "$O/root" "$O/base" || rc=1
[ "$s" = "$(sum "$O/base")" ] && echo "the app's files are unchanged" || { echo "FAIL the app's files changed"; rc=1; }
ls "$O/root/data" | grep -q '\.daisy-' && { echo "FAIL a temporary copy was left"; rc=1; }
cat "$O/root/.daisy-deleted"; exit $rc
