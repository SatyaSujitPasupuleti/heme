# Portable ZIP preview

The portable command uses Blood 0.0.25 and its standard library. It runs independently of AppKit, Rust and the native compression libraries. Use a new output path. Run these commands from the engine directory with Blood on PATH.

```sh
blood check
blood test
blood build engine.main -o heme-zip.exe
./heme-zip.exe pack bundle.zip main.blood zip.blood
./heme-zip.exe unpack bundle.zip extracted
```

## Supported inputs

- Flat, unencrypted ZIP32 and ZIP64 archives with unique regular file names. Use UTF-8 basenames of at most 255 bytes. Avoid Windows device names, trailing dots and spaces.
- Store and streaming Deflate with 256 KiB chunks and a 32 KiB decode history. The writer samples large inputs and favors level 1. For repeated compressible chunks it tries level 6 and keeps the smaller representation. Reuse requires a full byte comparison.
- Up to four workers can extract independent members. A single Deflate stream decodes serially. A large stored file can overlap reads with checksum calculation and writes using two 1 MiB buffers. Extraction limits are 500,000 entries and 64 GiB total output. The host command line also limits the number of input names during creation.
- Use canonical ZIP64 size and offset fields. Split archives, unrelated extra fields, comments, nested paths and data descriptors are outside this preview.
- Both commands require new destinations. They remove newly created output on ordinary failures. Use trusted fixtures while testing. A hard interruption can leave partial output.

## What the macOS app shares

[ZIP records](../engine/zip.blood) implements local and central header encoding, validates central records and decodes ZIP64 extra sizes. The macOS app calls this code while retaining the existing parallel codecs, large-file streaming, ZIP64 directory handling and encrypted paths. The [portable command](../engine/portable.blood) exercises Blood Deflate and CRC directly.

## Verification

Run `python3 tests/portable_zip.py engine/heme-zip.exe` from the repository root. The test reads Blood archives with Python and Python archives with Blood, checks SHA-256 manifests, damages Store, Deflate and ZIP64 records, checks destination cleanup and fails at 20 MiB. The stricter review target is below 10 MiB for each measured CLI process. Inspect every peak against that target. See the [latest results](BENCHMARKS.md#portable-zip-results). Measurements include process startup. Linux uses GNU time, macOS uses wait4 and Windows uses peak working set. Compare results on the same OS and hardware.

Manual GitHub Actions runs also verify a 4,097 MiB Deflate file, a 2,096 MiB stored file and 1,025 Deflate members totaling 2,050 MiB. Set `HEME_LARGE_ZIP=true` to include these checks locally. Allow 10 GiB free. Python independently reads both outputs and both extractors read the same Blood archive. Compare elapsed time alongside archive size since compression levels differ. Windows uses system tar, Linux uses zip/unzip and macOS uses ditto except for the 4,097 MiB case where zip/unzip replaces ditto after a CRC failure.

To compare app builds, save the earlier executable outside Git and run the following from the repository root after rebuilding.

```sh
mkdir -p benchmarks/results
python3 benchmarks/pack_eval.py --baseline experiments/base --tools before Heme --runs 3 --profiles mixed small gib zip64 --output paired-pack.json
python3 benchmarks/unzip_eval.py --baseline experiments/base --tools before Heme --runs 3 --profiles mixed tiny10k gib zip64 --output paired-read.json
```

These tests generate multi-gigabyte data. The reports stay local. Compare medians, archive sizes, peak memory and all validation results before promoting a path into the app.
