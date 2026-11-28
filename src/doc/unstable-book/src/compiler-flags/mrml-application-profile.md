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
