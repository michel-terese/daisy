#!/bin/bash
# Starting another converted program, and pipes (tests/process/proc.c), on this Mac: prints "process: N checks, 0 failed".
cd "$(dirname "$0")/../.." || exit 1; O=$(mktemp -d "${TMPDIR:-/tmp}/daisy-process.XXXXXX"); trap 'rm -rf "$O"' EXIT; mkdir "$O/root" "$O/root/data"
clang -target arm64-apple-macos13 -O1 -w -DCHILD -o "$O/echo.exe" tests/process/proc.c || exit 1
clang -target arm64-apple-macos13 -O1 -g -w -Iruntime -Iruntime/arm64 -Wl,-undefined,dynamic_lookup -o "$O/t" tests/process/proc.c runtime/{k32_core,k32_files,support,overlay,lowheap}.c || exit 1
perl -e 'alarm 60; exec @ARGV' "$O/t" "$O/root" 2> "$O/log"; rc=$?; [ $rc = 0 ] || tail -5 "$O/log"; exit $rc
