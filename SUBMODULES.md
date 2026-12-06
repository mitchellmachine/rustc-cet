# Vendored Rust dependencies

Rust upstream commit `522d96a5707c154b15960db186c03b84a52b4efb` from [https://github.com/rust-lang/rust.git](https://github.com/rust-lang/rust.git).

These sources are tracked in the main Git repository. The entries below record the pins and settings from Rust's upstream module manifests.

| Path | Upstream repository | Pinned commit | Manifest settings |
| --- | --- | --- | --- |
| `library/backtrace` | https://github.com/rust-lang/backtrace-rs.git | `d902726a1dcdc1e1c66f73d1162181b5423c645b` | shallow=true |
| `src/doc/book` | https://github.com/rust-lang/book.git | `c976903459e37407cfa6964530ea3469957b3549` | shallow=true |
| `src/doc/edition-guide` | https://github.com/rust-lang/edition-guide.git | `ab8544aeed7b792984366aa122ac19bd47ad9a2f` | shallow=true |
| `src/doc/embedded-book` | https://github.com/rust-embedded/book.git | `637b4a0244e16ec391a60184ae0c86b550ffc24b` | shallow=true |
| `src/doc/nomicon` | https://github.com/rust-lang/nomicon.git | `b0bb569883a3e65ab19d4f1adf1b8dbc1629d0a6` | shallow=true |
| `src/doc/reference` | https://github.com/rust-lang/reference.git | `c4b085f522ff985974ce663697f9b2049bb93891` | shallow=true |
| `src/doc/rust-by-example` | https://github.com/rust-lang/rust-by-example.git | `dcc14f912bf8790792a2df082eddc82ab2539229` | shallow=true |
| `src/gcc` | https://github.com/rust-lang/gcc.git | `5fbd0b0bc04fb33aec1edc23bcc207b4ea52120f` | shallow=true |
| `src/llvm-project` | https://github.com/rust-lang/llvm-project.git | `bd7951a39a64ff0079af1bdbe48711edb39b059f` | branch=rustc/23.1-2026-07-22, shallow=true |
| `src/tools/cargo` | https://github.com/rust-lang/cargo.git | `39eba940bf913a566c4763c836cbe24b9f975200` | shallow=true |
| `src/tools/enzyme` | https://github.com/rust-lang/enzyme.git | `00bc436d4390d15606e51a217817e07d508c2e89` | shallow=true |
| `src/tools/rustc-perf` | https://github.com/rust-lang/rustc-perf.git | `f49889fcaeeaf6e42e04e56ca18144575c1cf956` | shallow=true |
| `src/tpde` | https://github.com/rust-lang/tpde.git | `050927ee81dc11a9e599fa2524ff0eef16daf51a` | shallow=true |
| `src/tpde/deps/args` | https://github.com/Taywee/args.git | `cc2368ca0d8a962862c96c00fe919e1480050f51` | name=deps/args, branch=master |
| `src/tpde/deps/disarm` | https://github.com/aengelke/disarm.git | `8770f6d6f0c62e7e008f4bf0e04d22197ecb98e3` | name=deps/disarm, branch=master |
| `src/tpde/deps/doxygen-awesome-css` | https://github.com/jothepro/doxygen-awesome-css.git | `46483f1e5a70ffb9ecd3b82d0a1cd1b24edf13da` | name=deps/doxygen-awesome-css |
| `src/tpde/deps/fadec` | https://github.com/aengelke/fadec.git | `3994d89500985491b1a7ccc17827a22058b3de49` | name=deps/fadec, branch=master |
| `src/tpde/deps/spdlog` | https://github.com/gabime/spdlog.git | `27cb4c76708608465c413f6d0e6b8d99a4d84302` | name=tp/spdlog |

## Merge an upstream update

From your fork branch, use the full commit ID of the Rust revision you want to merge.

```sh
python3 src/etc/import-rust-upstream.py FULL_RUST_COMMIT_ID
git merge --no-ff upstream-vendored
```

The importer advances `upstream-vendored` with one snapshot of Rust and its exact dependency pins. The merge uses the previous snapshot as its common base, so Git preserves independent fork edits and surfaces overlapping changes.
A fresh clone can recover the upstream branch from the most recent imported snapshot reachable from the current branch.

The flattened fork can build the LLVM source in this checkout. For a local build, use `./x build --set llvm.download-ci-llvm=false --set rust.download-rustc=false` or supply a matching external LLVM through `target.<host>.llvm-config`.
