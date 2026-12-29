#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p .codec
(
    cd engine
    blood=../.blood/bin/blood
    "$blood" check
    "$blood" test
    "$blood" build engine --emit staticlib --emit-header ../.codec/engine.h -o ../.codec/engine.a
)

sh protected/build.sh --locked
python3 scripts/section_codec.py
(
    cd .codec
    lib=../vendor/libdeflate/lib
    clang -O3 -I"$lib" -c "$lib/utils.c" "$lib/crc32.c" deflate_compress.c \
        "$lib/deflate_decompress.c" "$lib/arm/cpu_features.c"
    ar rcs libfast.a utils.o crc32.o deflate_compress.o deflate_decompress.o cpu_features.o
)

app="Heme.app/Contents"
mkdir -p "$app/MacOS"
cp macos/Info.plist "$app/"
mkdir -p "$app/Resources"
cp vendor/libdeflate/COPYING "$app/Resources/libdeflate-LICENSE.txt"
cp vendor/unrar/license.txt "$app/Resources/UnRAR-LICENSE.txt"
cp vendor/sevenz-rust/LICENSE "$app/Resources/sevenz-rust-LICENSE.txt"
python3 scripts/rar_codec.py
make -C .codec/unrar-fast -j4 lib DEFINES=-D_FILE_OFFSET_BITS=64 LDFLAGS=../libfast.a
sh scripts/link.sh macos/App.m "$app/MacOS/Heme"
