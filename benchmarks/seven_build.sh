set -eu
mkdir -p experiments/seven
sh protected/build.sh --locked
sh scripts/link.sh tests/test_password.m experiments/seven/driver
