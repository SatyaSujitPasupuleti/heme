# Archive benchmarks

Run from the project root after [building Heme](../README.md). Keep generated archives, detailed timings, local paths and manifests out of Git. Use synthetic files only. Historical reports remain local. Some older report generators rely on earlier trials and cannot recreate them from a clean checkout.

## Reference setup

```sh
mkdir -p benchmarks/results
git clone https://github.com/Sujalx77/Rustyrar.git reference
git -C reference checkout 5b1c36ffdac931165b5559409bda660a5fbf18fb
CARGO_HOME="$PWD/.cargo" cargo build --manifest-path reference/Cargo.toml --locked --release -p rustyrar-cli
```

## Workloads

- ZIP creation runs with `python3 benchmarks/pack_eval.py --runs 3 --tools Heme --profiles mixed large small --output pack-final.json`. Use `sh benchmarks/run-unzip.sh` for extraction.
- For 7Z, allow at least 30 GiB free. Run `sh benchmarks/seven_suite.sh` on fresh fixtures. Verify saved evidence with `python3 benchmarks/report_seven.py`. Native macOS tar lacks protected 7Z support in the tested environment.
- RAR integration requires the separately licensed RARLAB 6.24 CLI with RAR4 creation support at experiments/rar/rar. Run `python3 tests/test_rar.py`. For multi-gigabyte comparisons run benchmarks/rar_prepare.py, benchmarks/rar_heavy.py and then `python3 benchmarks/rar_eval.py rar-proof 3`. Allow 20 GiB free and substantial disk writes.

## Reporting

Use the same input and archive for all readers. Compare file names, lengths and SHA-256 outside the timer. Record peak RSS, elapsed time, archive size, tool versions and unsupported cases. Share a reviewed summary. Never count a failed decode as a timing success.
