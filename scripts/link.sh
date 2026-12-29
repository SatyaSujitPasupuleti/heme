#!/bin/sh
# Link the app and integration drivers against the same archive engine.
set -eu
clang -O2 -fobjc-arc -I. -Imacos -I.codec "$1" \
    .codec/engine.a .codec/unrar-fast/libunrar.a .codec/libfast.a \
    protected/target/release/libheme_protected.a \
    -framework Cocoa -framework Security -framework LocalAuthentication \
    -larchive -lz -lc++ -lbz2 -o "$2"
