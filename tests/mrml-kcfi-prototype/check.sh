#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 4 ] || [ "$#" -gt 5 ]; then
    echo "usage: $0 ORACLE_RUSTC ORACLE_CARGO LLVM_OBJDUMP RUST_LIBRARY_SOURCE [std]" >&2
    exit 2
fi

export RUSTC
RUSTC=$(realpath "$1")
cargo=$(realpath "$2")
objdump=$(realpath "$3")
export __CARGO_TESTS_ONLY_SRC_ROOT
__CARGO_TESTS_ONLY_SRC_ROOT=$(realpath "$4")
export RUSTFLAGS='-Zsanitizer=kcfi -Zcf-protection=full -Cpanic=abort'
unset CARGO_ENCODED_RUSTFLAGS
export CARGO_TARGET_DIR=target
export LC_ALL=C

source=$(dirname "$(realpath "$0")")
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
mkdir "$scratch/src"
case "${5:-no_std}" in
    no_std)
        cp "$source/main.rs" "$scratch/src/main.rs"
        libraries=core,compiler_builtins
        profile=debug
        cargo_flags=()
        link_flags=(-Clink-arg=-lc)
        ;;
    std)
        cp "$source/std.rs" "$scratch/src/main.rs"
        libraries=std,panic_abort
        profile=release
        cargo_flags=(--release)
        link_flags=(-Clink-arg=-Wl,-z,cet-report=error)
        ;;
    *)
        echo "unsupported KCFI test mode: $5" >&2
        exit 2
        ;;
esac
cd "$scratch"
cat > Cargo.toml <<'TOML'
[package]
name = "oracle6-kcfi"
version = "0.1.0"
edition = "2024"
TOML

target=x86_64-unknown-linux-gnu
"$cargo" rustc -Zbuild-std="$libraries" --target "$target" "${cargo_flags[@]}" \
    -- --emit=llvm-ir,obj,link "${link_flags[@]}"
output="target/$target/$profile"
mapfile -t ir < <(find "$output" -name 'oracle6_kcfi*.ll' -type f)
test "${#ir[@]}" -eq 1
grep -m 1 '!kcfi_type' "${ir[0]}"
grep -m 1 '"kcfi"(' "${ir[0]}"
"$objdump" --disassemble-symbols=mrml_kcfi_increment,mrml_kcfi_indirect \
    --no-show-raw-insn "$output/oracle6-kcfi" > linked-symbols.txt
cat linked-symbols.txt
grep -q 'endbr64' linked-symbols.txt
grep -q 'ud2' linked-symbols.txt
ulimit -c 0
"$output/oracle6-kcfi"
echo 'Linux KCFI and ENDBR64 probe returned 42 through a valid indirect call'
