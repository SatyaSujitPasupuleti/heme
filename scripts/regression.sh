#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
unset PYTHONOPTIMIZE
python3 tests/test_unzip_checks.py
sh scripts/build.sh
sh tests/smoke.sh
python3 tests/verify_zip.py
if test -x experiments/rar/rar; then
  python3 tests/test_password.py
else
  echo 'RAR fixture generator unavailable. Running ZIP and 7Z password tests.'
  python3 tests/test_password.py --skip-rar
fi
