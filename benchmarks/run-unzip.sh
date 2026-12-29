#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p benchmarks/results
sh scripts/build.sh
sh tests/smoke.sh
python3 tests/verify_zip.py
python3 tests/test_unzip_checks.py
python3 benchmarks/unzip_eval.py --runs "${RUNS:-3}" --output unzip-suite.json
python3 benchmarks/report_unzip.py unzip-suite.json
