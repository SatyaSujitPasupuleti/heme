#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p benchmarks/results
sh benchmarks/seven_build.sh
for profile in source heavy; do
  if [ ! -f "experiments/rar-fixtures/$profile.json" ]; then
    if [ "$profile" = source ]; then python3 benchmarks/rar_prepare.py --source-only
    else python3 benchmarks/rar_heavy.py --source-only
    fi
  fi
  run_case() {
    python3 benchmarks/seven_eval.py "$profile" "$1" "$2" "$3" pack
    python3 benchmarks/seven_eval.py "$profile" "$1" "$2" "$3" heme,rust,mac
  }
  for locked in 0 1; do
    run_case heme "$locked" checked
    run_case rust "$locked" ref
  done
  run_case mac 0 lz
done
profile=source
run_case mac 0 ref
python3 benchmarks/seven_eval.py source mac 1 ref pack
python3 benchmarks/report_seven.py --collect
