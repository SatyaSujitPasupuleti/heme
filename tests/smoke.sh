#!/bin/sh
set -eu
bin="./Heme.app/Contents/MacOS/Heme"
d=$(mktemp -d)
mkdir -p "$d/sample/sub"
echo hello > "$d/sample/sub/世界.txt"
head -c 250000 /dev/urandom > "$d/sample/data"
"$bin" 3 "$d/sample" "$d/test.zip"
"$bin" 0 "$d/test.zip" -
"$bin" 1 "$d/test.zip" -
"$bin" 2 "$d/test.zip" "$d/out"
diff -r "$d/sample" "$d/out/sample"
if "$bin" 2 "$d/sample/data" "$d/bad"; then exit 1; fi
test ! -e "$d/bad"
echo PASS
