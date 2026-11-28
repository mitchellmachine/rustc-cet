#!/usr/bin/env bash
# Check genuine CET properties, an unmarked linker input, and loader activation.
set -euo pipefail
if [ "$#" -lt 2 ] || [ "$#" -gt 3 ] || { [ "$#" -eq 3 ] && [ "$3" != "--require-runtime" ]; }; then
    echo "usage: $0 PACKAGED_RUSTC PROFILE_VERIFIER [--require-runtime]" >&2
    exit 2
fi
rustc=$(realpath "$1")
verifier=$(realpath "$2")
target=x86_64-unknown-linux-gnu
commit=$("$rustc" -vV | awk '/^commit-hash:/ {print $2}')
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
unset LD_PRELOAD LD_AUDIT GLIBC_TUNABLES
cat > app.rs <<'RS'
fn main() {
    let status = std::fs::read_to_string("/proc/self/status").expect("thread status");
    match status.lines().find_map(|line| line.strip_prefix("x86_Thread_features:")) {
        Some(features) if features.split_whitespace().any(|feature| feature == "shstk") => {
            println!("shadow-stack=enabled");
        }
        Some(_) => println!("shadow-stack=disabled"),
        None => println!("shadow-stack=unavailable"),
    }
}
RS
args=(--edition=2024 --crate-type=bin --target="$target" app.rs)
"$rustc" "${args[@]}" -Zmrml-application-profile -o profile-app
python3 "$verifier" ./profile-app --compiler-commit "$commit" --target "$target" --require-cet
"$rustc" "${args[@]}" -Clink-arg=-Wl,-z,cet-report=error -o audited-app
"$rustc" "${args[@]}" -Zcf-protection=none -o opt-out
PYTHONDONTWRITEBYTECODE=1 python3 - "$verifier" <<'PY'
from pathlib import Path
import runpy
import sys

verify_elf = runpy.run_path(sys.argv[1])["verify_elf"]
for file, expected in [("audited-app", True), ("opt-out", False)]:
    observed = verify_elf(Path(file).read_bytes())
    assert observed["elf_ibt_property"] == expected, observed
    assert observed["elf_shstk_property"] == expected, observed
    print(file, observed)
PY

# This is our freshly linked program. Check the native runtime files selected
# by its loader, including the interpreter. The kernel vDSO has no disk path.
ldd ./audited-app > shared-runtime.txt
if grep -q 'not found' shared-runtime.txt; then
    cat shared-runtime.txt >&2
    exit 1
fi
mapfile -t libraries < <(awk 'substr($1,1,1)=="/" {print $1} substr($3,1,1)=="/" {print $3}' shared-runtime.txt)
test "${#libraries[@]}" -gt 0
for library in "${libraries[@]}"; do
    printf '%s\n' "$library"
    readelf --notes "$library" | grep -E 'x86 feature:.*IBT.*SHSTK'
done

# Exercise an ordinary non-CET object without ever executing it.
printf 'int unmarked_input(void) { return 0; }\n' > control.c
cc -c -fcf-protection=none control.c -o control.o
if "$rustc" "${args[@]}" -Clink-arg=-Wl,-z,cet-report=error -Clink-arg=control.o \
        -o rejected-app > rejected.log 2>&1; then
    echo "strict GNU ld link accepted the unmarked input" >&2
    exit 1
fi
grep -m 1 'control.o.*missing IBT and SHSTK' rejected.log

positive=$(./profile-app)
negative=$(./opt-out)
printf 'default %s\nopt-out %s\n' "$positive" "$negative"
if grep -qw user_shstk /proc/cpuinfo; then
    test "$positive" = shadow-stack=enabled
    test "$negative" = shadow-stack=disabled
    echo 'Linux loader activated userspace shadow stacks for the marked binary'
else
    echo 'Linux userspace shadow stacks unavailable on this kernel/CPU'
    if [ "${3:-}" = --require-runtime ]; then exit 1; fi
fi
