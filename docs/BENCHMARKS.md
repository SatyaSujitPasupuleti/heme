# Archive benchmarks

Run from the project root after [building Heme](../README.md). Keep generated archives, detailed timings, local paths and manifests out of Git. Use synthetic files only. Historical reports remain local. Some older report generators rely on earlier trials and cannot recreate them from a clean checkout.

## Portable ZIP results

Three independent [workflow](../.github/workflows/regression.yml) runs on 29 December 2026 tested the same Blood 0.0.25 CLI source (`engine` Git tree `3b091edca21d`) on macOS 15, Windows Server 2025 and Ubuntu 24.04. Each cell shows **Heme / system tool** median elapsed seconds. Lower is faster. Wins compare extraction times within each run. The desktop app and RustyRAR were outside this comparison.

| Runner | Input | Pack (s) | Extract (s) | Extraction wins |
| --- | --- | ---: | ---: | ---: |
| macOS | ZIP64 | 2.71 / 16.35 | 3.39 / 13.73 | 3/3 |
| macOS | Many files | 0.38 / 5.11 | 1.58 / 1.25 | 2/3 |
| macOS | Binary | 1.61 / 38.71 | 0.86 / 2.30 | 3/3 |
| Windows | ZIP64 | 2.39 / 23.23 | 20.09 / 26.10 | 3/3 |
| Windows | Many files | 1.09 / 11.52 | 1.84 / 2.66 | 3/3 |
| Windows | Binary | 16.81 / 61.34 | 11.28 / 1.78 | 1/3 |
| Linux | ZIP64 | 0.77 / 15.80 | 23.60 / 24.36 | 3/3 |
| Linux | Many files | 0.47 / 8.07 | 5.67 / 8.94 | 3/3 |
| Linux | Binary | 15.84 / 46.54 | 6.26 / 9.92 | 3/3 |

Heme packed faster in all 27 trials. The highest measured Heme process peaks were **8.28 MiB on macOS**, **7.90 MiB on Windows** and **5.96 MiB on Linux**. These runs used a 20 MiB assertion and a separate review of the 10 MiB target. The portable harness now fails at 10 MiB. These measurements exclude the GUI and fixture generator.

### Compression trade-offs

| Synthetic input | Heme archive (bytes) | System archive range (bytes) |
| --- | ---: | ---: |
| ZIP64 · one 4,097 MiB repetitive file | 8,948,585 | 8,332,787–8,339,581 |
| Many files · 1,025 × 2 MiB repetitive CSV | 5,098,768 | 4,354,784–4,383,484 |
| Binary · one 2,096 MiB pseudorandom file | 2,197,815,416 | 2,198,171,486–2,198,485,913 |

Heme can reuse byte-identical sections and store incompressible data directly. The repetitive files favor reuse. Compression levels and storage decisions differ across tools. The results say little about unique mixed-content files.

### Reproduce the comparison

1. Build the [portable CLI](ZIP.md). Allow at least 10 GiB of free space and install Python 3.10 or later. Linux needs GNU time, zip and unzip.
2. From the repository root, run `HEME_LARGE_ZIP=true python3 tests/portable_zip.py engine/heme-zip.exe` three times. In PowerShell set `$env:HEME_LARGE_ZIP = "true"` and run `python tests/portable_zip.py engine/heme-zip.exe`. Alternatively, dispatch the Heme workflow three times on the same revision.
3. Require every verification marker and inspect each peak before computing medians. The [harness](../tests/portable_zip.py) checks both writers with Python’s ZIP reader and verifies extracted names and SHA-256 hashes against the source. Both readers receive the same Heme archive. Timing includes process startup and excludes independent verification.

Windows uses system tar. Linux uses zip and unzip. macOS uses ditto except for ZIP64, where zip and unzip replace ditto after a CRC failure. Peak memory comes from wait4 on macOS, GNU time on Linux and peak working set on Windows.

The harness runs Heme first. Cache state, disk throughput and runner load can change the outcome. For Windows binary extraction, the system tool ranged from 1.34 to 23.43 seconds. On macOS many-file extraction, Heme won two paired trials despite a slower median. Use more trials and alternate execution order before drawing broader conclusions.

## Desktop reference setup

```sh
mkdir -p benchmarks/results
git clone https://github.com/Sujalx77/Rustyrar.git reference
git -C reference checkout 5b1c36ffdac931165b5559409bda660a5fbf18fb
CARGO_HOME="$PWD/.cargo" cargo build --manifest-path reference/Cargo.toml --locked --release -p rustyrar-cli
```

## Workloads

- For ZIP creation, run `python3 benchmarks/pack_eval.py --runs 3 --tools Heme --profiles mixed large small --output pack-final.json`. Omit `--tools Heme` to include RustyRAR and ditto. For multi-gigabyte inputs use `--profiles gib binary zip64 changing`.
- For ZIP extraction, run `sh benchmarks/run-unzip.sh` for the full comparison or `python3 benchmarks/unzip_eval.py --runs 3 --tools Heme --profiles mixed small` for a short check. Run `python3 tests/verify_wide.py` separately to verify ZIP64 offsets beyond 4 GiB. Allow 14 GiB free for that test.
- For 7Z, allow at least 30 GiB free. Run `sh benchmarks/seven_suite.sh` on fresh fixtures. Verify saved evidence with `python3 benchmarks/report_seven.py`. Native macOS tar lacks protected 7Z support in the tested environment.
- RAR integration requires the separately licensed RARLAB 6.24 CLI with RAR4 creation support at experiments/rar/rar. Run `python3 tests/test_rar.py`. For multi-gigabyte comparisons run benchmarks/rar_prepare.py, benchmarks/rar_heavy.py and then `python3 benchmarks/rar_eval.py rar-proof 3`. Allow 20 GiB free and substantial disk writes.

## Reporting

Use the same input and archive for all readers. Compare file names, lengths and SHA-256 outside the timer. Record peak RSS, elapsed time, archive size, tool versions and unsupported cases. Share a reviewed summary. Never count a failed decode as a timing success.
