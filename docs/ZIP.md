# Portable ZIP preview

The portable command uses Blood 0.0.25 and its standard library. It runs independently of AppKit, Rust and the native compression libraries. Use a new output path. Run these commands from the engine directory with Blood on PATH.

```sh
blood check
blood test
blood build engine.main -o heme-zip.exe
./heme-zip.exe pack bundle.zip first.txt second.bin
./heme-zip.exe unpack bundle.zip extracted
```

## Supported inputs

- Flat, unencrypted ZIP32 archives with unique regular file names. The writer takes each input’s host-specific basename. Use UTF-8 names of at most 255 bytes. Avoid Windows device names, trailing dots and spaces.
- Deflate up to 2 MiB per file. The writer stores data if compression does not reduce its size. Larger files stream through a 512 KiB buffer using Store. The reader rejects larger Deflate members.
- The central directory is limited to 1 MiB. The writer reserves ZIP64 sizes beginning at 4,278,190,080 bytes per member and requires the start of the directory to fit below the ZIP32 sentinel. The preview rejects entries requiring ZIP64, nested paths, extra fields, comments, descriptors or other unsupported layouts.
- Both commands require new destinations. They remove newly created output on ordinary failures. Use trusted fixtures while testing. A hard interruption can leave partial output.

## What the macOS app shares

[ZIP records](../engine/zip.blood) implements local and central header encoding, validates central records and decodes ZIP64 extra sizes. The macOS app calls this code while retaining the existing parallel codecs, large-file streaming, ZIP64 directory handling and encrypted paths. The [portable command](../engine/portable.blood) exercises Blood Deflate and CRC directly.

## Verification

Run `python3 tests/portable_zip.py engine/heme-zip.exe` from the repository root. The test reads Blood archives with Python and Python archives with Blood, checks SHA-256 manifests, damages a stored member, checks destination cleanup and enforces the 20 MiB peak target. Measurements include process startup. Linux uses GNU time, macOS uses wait4 and Windows uses peak working set. Compare results on the same OS and hardware.

Manual GitHub Actions runs also verify a 2,096 MiB stored file and 1,025 Deflate members totaling 2,050 MiB. Set `HEME_LARGE_ZIP=true` to include these checks locally. Allow at least 6 GiB free.

To compare app builds, save the earlier executable outside Git and run the following from the repository root after rebuilding.

```sh
mkdir -p benchmarks/results
python3 benchmarks/pack_eval.py --baseline experiments/base --tools before Heme --runs 3 --profiles mixed small gib zip64 --output paired-pack.json
python3 benchmarks/unzip_eval.py --baseline experiments/base --tools before Heme --runs 3 --profiles mixed tiny10k gib zip64 --output paired-read.json
```

These tests generate multi-gigabyte data. The reports stay local. Compare medians, archive sizes, peak memory and all validation results before promoting a path into the app.
