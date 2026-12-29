set -eu
if [ -x .cargo/bin/cargo ]; then
 export CARGO_HOME="$PWD/.cargo" RUSTUP_HOME="$PWD/.rustup" PATH="$PWD/.cargo/bin:$PATH"
fi
# Enable the pinned RustCrypto AES crate’s runtime ARM hardware dispatch.
if [ "$(uname -m)" = arm64 ]; then export RUSTFLAGS="${RUSTFLAGS:-} --cfg aes_armv8"; fi
cargo build --release --manifest-path protected/Cargo.toml "$@"
