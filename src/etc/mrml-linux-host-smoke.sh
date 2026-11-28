#!/usr/bin/env bash
# Verify the portable Cargo with the last published compiler as a baseline.
set -euo pipefail
source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
if [ "$#" -gt 1 ]; then
    echo "usage: $0 [ORACLE_6_BASELINE_ARCHIVE]" >&2
    exit 2
fi
cached=
if [ "$#" -eq 1 ]; then cached=$(realpath -- "$1"); fi
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"

target=x86_64-unknown-linux-gnu
archive=rust-oracle-6-$target.tar.xz
baseline=85bc884f8894f553784c0081be2ec35fca85c4b9
if [ -n "$cached" ]; then
    cp -- "$cached" "$archive"
else
    curl --proto '=https' --fail --location --silent --show-error --retry 2 \
        "https://github.com/mitchellmachine/rustc-cet/releases/download/oracle-6/$archive" -o "$archive"
fi
printf '%s  %s\n' a1797954a9457b160aa9a5485409301522791c9db2b0d3ecaa8f56ac7970605a \
    "$archive" | sha256sum --check
tar -xJf "$archive"
"$source_dir/mrml-linux-portable-cargo.sh" "$scratch"

prefix="$scratch/prefix"
"./rust-oracle-6-$target/install.sh" --prefix="$prefix" --disable-ldconfig \
    --components="rustc,rust-std-$target,rustc-llvm-runtime,rustfmt-preview,clippy-preview"
package="cargo-nightly-$target"
tar -xJf "$package.tar.xz"
"./$package/install.sh" --prefix="$prefix" --disable-ldconfig

getconf GNU_LIBC_VERSION
uname -r
grep -m1 -oE '\buser_shstk\b' /proc/cpuinfo || true
export PATH="$prefix/bin:$PATH" RUSTC="$prefix/bin/rustc" CARGO_HOME="$scratch/cargo-home"
unset LD_LIBRARY_PATH
rustc -vV | tee compiler.txt
grep -Fx "commit-hash: $baseline" compiler.txt
cargo --version | grep -F ae8f06eb4
readelf -d "$prefix/bin/cargo" > cargo-dependencies.txt
if grep -Eq 'libssl\.so|libcrypto\.so|libcurl\.so' cargo-dependencies.txt; then
    echo 'The portable Cargo unexpectedly needs host SSL or curl libraries' >&2
    exit 1
fi

mkdir -p probe/src
cat > probe/Cargo.toml <<'TOML'
[package]
name = "oracle-ubuntu-check"
edition = "2024"
version = "0.1.0"
TOML
cat > probe/src/main.rs <<'RUST'
fn main() {
    println!("portable Cargo and Oracle rustc ran together");
}
RUST
cd probe
test "$(cargo run --offline --quiet)" = 'portable Cargo and Oracle rustc ran together'
cargo fmt --check
cargo clippy --offline -- -D warnings
echo 'Oracle portable Cargo and baseline compiler passed'
