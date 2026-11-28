# `mrml-application-profile`

`-Zmrml-application-profile` selects an experimental policy for a linked Rust
2024 application. The ordinary Rust driver and systems builds keep their
existing behavior when the flag is absent.

The prototype supports direct `rustc` invocations with a single crate root and
an explicit `x86_64-unknown-linux-gnu` or `x86_64-pc-windows-gnullvm` target.
Use the installed compiler sysroot and trusted companion linker. The approved
inputs are the source path, `--edition=2024`, `--crate-type=bin`, `--target`,
an optional `--crate-name` or `--emit=link`, and a fresh file path passed with
`-o`.

```sh
rustc -Zmrml-application-profile --edition=2024 --crate-type=bin \
  --target=x86_64-unknown-linux-gnu -o app app.rs
python3 src/etc/verify-mrml-application-profile.py app \
  --compiler-commit FULL_RUSTC_COMMIT --target x86_64-unknown-linux-gnu
```

The application forbids `unsafe_code` through the compiler's post-expansion
lint, including unsafe extern blocks and expanded local macros. Explicit
external crates, additional library search paths, alternative sysroots, arbitrary
linker controls, lint overrides, and unstable crate features are unsupported.
The compiler and the installed sysroot are trusted. Their internal unsafe
implementations, native runtime, and built-in macros remain part of that trust
boundary. Versioned service imports are unsupported in this first scope and
are recorded as JSON `null`.

Rustc writes `app.mrml-profile.json` after a successful link. The report records
the compiler commit when available, the scope applied, and a SHA-256 digest of
the executable bytes. Build in a caller-controlled directory with one writer
per artifact and keep the report with that exact artifact. The independent
checker validates its fields and the artifact digest. Trust in the report's
provenance requires a trusted compiler and build process. Anyone who controls
both files can construct a matching digest. This profile neither admits an
application nor grants any capabilities or establishes CET enforcement.

## Independent linked-executable checks

The checker reads the linked file once, hashes those bytes, and uses the same
bytes to read the executable headers. It rejects malformed or unsupported
layouts, including executables over 256 MiB. It does not parse instruction
coverage, transitively inspect the loaded libraries, or predict the loader's
policy.

On Linux it requires an x86-64 ELF PIE, a non-executable GNU stack, a mapped
GNU RELRO segment, immediate dynamic binding, and no writable-executable
load pages. It reports the IBT and SHSTK features from the final mapped
GNU property note. Add `--require-cet` to reject Linux artifacts missing
either feature. Usual Linux startup inputs can cause the linker to omit
these features even when rustc emitted ENDBR64 and CET properties in the
application object. The checker never adds a property to an executable.

On Windows it requires an AMD64 PE32+ executable with high-entropy ASLR,
base relocations, NX, no writable-executable sections, and a consistent
CET compatibility entry in the final PE debug directory. That entry lets
Windows make a shadow-stack policy decision. Loader activation depends on
the OS, hardware, and process policy.

The checker prints the observed metadata as JSON. A successful result is
one input to admission. Authenticate the build and report, inspect the
actual runtime dependencies and loader policy, and validate stack guard
and mitigation activation through the intended boot path separately.

## Linux engineering probes

`./x test tests/run-make/mrml-stack-probe` uses a disposable thread with a
protected guard page on x86-64 Linux. A normal Rust frame fits. A larger
Rust frame exits through the test's signal handler only when the fault
address is in the protected page. The test exercises the host's stack
mapping and the compiler's normal stack probes.

`tests/mrml-kcfi-prototype/check.sh RUSTC CARGO LLVM_OBJDUMP LIBRARY`
uses the named native Linux toolchain and this revision's `library/` sources.
It rebuilds `core` and `compiler_builtins` with upstream KCFI, explicit `-Zcf-protection=full`,
and abort panics, then checks LLVM IR, linked x86-64 instructions, and a valid indirect call in
an isolated `no_std` binary. It relies on the ordinary Linux C runtime to
enter the test. KCFI remains outside the application profile and requires
compatible Rust libraries and indirect call boundaries. The default Linux
toolchain does not carry a KCFI-instrumented standard library.

Pass the fifth argument `std` to run the KCFI probe with a release build of
the Linux x86-64 GNU standard library, Rust worker threads, and a strict GNU ld
CET input audit. It uses a direct syscall path for libc's weak syscall symbols
and public pthread stack sizing for the opt-in KCFI runtime. It needs matching
Rust libraries built with KCFI, explicit CET, and abort panics. Rust KCFI checks
the instrumented indirect calls. Native code and other cross-language call
boundaries need their own compatibility proof before using this configuration.

### Linux CET runtime distribution

The strict Linux profile takes a matching CET-enabled Rust standard library
and a compatible native linker, CRT, and dynamic runtime. Build the host
distribution on a GNU/Linux system whose native startup inputs already carry
both properties. Use the existing `x dist` settings for the host LLVM and
select real CET code generation when building the Rust libraries.

```sh
RUSTFLAGS_NOT_BOOTSTRAP=-Zcf-protection=full ./x dist extended --stage 2 \
  --config bootstrap.toml \
  --set target.x86_64-unknown-linux-gnu.optimized-compiler-builtins=false
```

This uses Rust compiler builtins on the selected host archive, so their
objects inherit the same codegen policy. Use a fresh installation prefix
for the resulting library and compiler. Never use linker options that add
feature bits without compatible input objects. The test below checks both
final notes independently, uses GNU ld's per-input CET audit, and checks
that a benign unmarked C object is rejected. On a Linux kernel and CPU with
`user_shstk`, it compares loader activation for default and opt-out processes.

```sh
tests/mrml-linux-cet/check.sh /path/to/prefix/bin/rustc \
  src/etc/verify-mrml-application-profile.py --require-runtime
```

The runtime check requires a CET-capable Linux loader and userspace shadow
stack support. Mainline Linux documents its IBT support for the kernel.
Checking userspace IBT object properties has a separate scope.
