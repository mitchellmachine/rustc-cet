# `cf-protection`

The tracking issue for this feature is: [#93754](https://github.com/rust-lang/rust/issues/93754).

------------------------

This option enables control-flow enforcement technology (CET) on x86; a more detailed description of
CET is available [here]. Similar to `clang`, this flag takes one of the following values:

- `none` - Disable CET instrumentation and compatibility metadata from this compiler.
- `branch` - Enable indirect branch tracking (`IBT`).
- `return` - Enable shadow stack (`SHSTK`).
- `full` - Enable both `branch` and `return`.

[here]: https://www.intel.com/content/www/us/en/develop/articles/technical-look-control-flow-enforcement-technology.html

This flag applies to the LLVM backend. The built-in x86-64 Linux GNU and musl targets
default to `full` for native code generated from LLVM modules without handwritten assembly.
The compiler checks for inline, global, and naked assembly when emitting the final object.
The built-in x86-64 Windows MSVC, GNU, and gnullvm targets emit ENDBR64 by default.
MSVC-style linkers and GNU-style LLD also receive a shadow-stack compatibility
request on these targets. Bare-metal
x86-64, UEFI, custom target JSON, and other targets keep their existing defaults.
Pass `none` to opt out. Linker-plugin LTO needs an explicit code-generation flag
because the external linker emits the native code. The automatic code-generation
settings apply to LLVM's native emitter.

On Linux, the linker combines the GNU properties of its inputs. Final image metadata
depends on the standard library, startup objects, native libraries, and linker.
Handwritten assembly must be audited before opting it into protection. After that
audit, this command rebuilds the standard library with an explicit setting:

```sh
$ RUSTFLAGS="-Z cf-protection=full" cargo +nightly build -Z build-std --target x86_64-unknown-linux-gnu
```

On these Windows targets, rustc passes `/CETCOMPAT` to MSVC-style linkers or
`--Xlink=/CETCOMPAT` to GNU-style LLD. The x86-64 Windows gnullvm target uses
LLVM MinGW Clang with LLD by default. It also supports direct GNU-style LLD
with `-Clinker=rust-lld`. The `return` and `full` settings request the same marker. The `none` and `branch` settings pass the corresponding
`/CETCOMPAT:NO` option. Explicit linker arguments can override the marker.
If the GNU-style linker flavor does not identify LLD, rustc leaves the image
marker to the linker or its driver. The PE debug directory flag records
shadow-stack compatibility. Windows policy and CPU support control enforcement.

### Detection

A CET-compatible ELF binary can carry the `IBT` and `SHSTK` tags, e.g.:

```sh
$ readelf -a target/x86_64-unknown-linux-gnu/debug/example | grep feature:
      Properties: x86 feature: IBT, SHSTK
```

On Linux, shadow-stack enforcement also requires CPU and kernel support and enablement by the loader or runtime.

### Troubleshooting

To display modules that are not CET enabled, examine the linker errors available when `cet-report` is enabled:

```sh
$ RUSTC_LOG=rustc_codegen_ssa::back::link=info rustc-custom -v -Z cf-protection=full -C link-arg="-Wl,-z,cet-report=warning" -o example example.rs
...
/usr/bin/ld: /.../build/x86_64-unknown-linux-gnu/stage1/lib/rustlib/x86_64-unknown-linux-gnu/lib/libstd-d73f7266be14cb8b.rlib(std-d73f7266be14cb8b.std.f7443020-cgu.12.rcgu.o): warning: missing IBT and SHSTK properties
```
