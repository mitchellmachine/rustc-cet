# Linux shadow-stack acceptance

Use the candidate compiler from `df75c16c97e310baa8accd9e056daa44cc2450c2`. The installed Linux package used for this test had archive SHA-256 `7fe0903b8dec6c31ea2d7b8389aaa17249e8c30024a1b8f566e981cfb1186b4f`. Check the archive against the signed candidate manifest before installing it in a scratch prefix.

Run the full link and runtime check on a Linux system with `user_shstk` and a loader that enables userspace shadow stacks by default.

```sh
tests/mrml-linux-cet/check.sh /prefix/bin/rustc \
  src/etc/verify-mrml-application-profile.py --require-runtime
```

For a diskless guest, build the marked profile and opt-out with the same installed compiler. The command above contains the probe and flags. Boot the guest with the two finished executables as its workload and their known runtime libraries at the executable's interpreter and library search paths. Mount guest `/proc`. Run both probes without `GLIBC_TUNABLES`, `LD_PRELOAD` or `LD_AUDIT`. Use `strace -e trace=arch_prctl` and read `x86_Thread_features` in each process. Expect a successful `ARCH_SHSTK_ENABLE` and `shstk` for the marked process, and no enable request and no `shstk` for the opt-out. Independently verify the marked executable with `--require-cet` and check the actual mapped loader, libc and libgcc notes with `readelf --notes`.

## Measured guest

Native QEMU 11.1.0 used WHPX, OVMF, `-machine q35,pic=off -cpu host,vmx=off`, and an Arch `7.3.6-arch1-1` kernel in a diskless, networkless guest. The guest kernel reported `user_shstk`. The marked ELF SHA-256 was `743b124ad8dd54377cfdf1a32918a596ce907b9b510766c88bdb65bf0b7d72fe` and its opt-out was `344bdc87ae4b4a10c7978accecd3904431af2c69e20d47886d3a6063b11031c8`. The marked executable, loader, libc and libgcc carried both IBT and SHSTK properties. The opt-out carried neither property.

| Guest userspace loader | Marked | Opt-out |
| --- | --- | --- |
| Fedora maintainer COPR `glibc-2.44-2.fc45.x86_64`, package default | `ARCH_SHSTK_ENABLE(1) = 0`, `ARCH_SHSTK_STATUS = 0`, thread `shstk` active | No enable request, thread `shstk` disabled |
| Stock Fedora 45 `glibc-2.44-1.fc45.x86_64`, package default | No enable request, disabled | No enable request, disabled |
| Upstream glibc 2.43 built using `--enable-cet`, loader default | No enable request, disabled | No enable request, disabled |
| Arch glibc 2.44 and Ubuntu glibc 2.43, package defaults | No enable request, disabled | No enable request, disabled |

The COPR and stock Fedora comparisons used the same Fedora 45 libgcc and changed only the matching loader/libc pair. The three RPM header signatures and signed payload digests were verified.

| RPM | SHA-256 |
| --- | --- |
| [Fedora COPR glibc test package](https://download.copr.fedorainfracloud.org/results/submachine/glibc-x86_64-SHSTK-Testing/fedora-45-x86_64/Packages/g/glibc-2.44-2.fc45.x86_64.rpm) | `15f0d822a3de4239e9bcb494e1b2c1f07fa57b6da208678c4306a36b3d46e5e5` |
| Stock Fedora 45 glibc `2.44-1.fc45` | `19eaa3d9a7f746feaac4e7f5240cd4def13cdff55077be3662e4b8defe9bf1e4` |
| Stock Fedora 45 libgcc `16.2.1-2.fc45.1` | `09dc7ce477aaa73c3d094e2ae7dec2c8dbe49a14f1e5c836fc8d3bbe45cc30b4` |

The COPR signing fingerprint was `6B69651B143651A196002DAA97C59312E666BC56`. The stock Fedora 45 signing fingerprint was `4F50A6114CD5C6976A7F1179655A4B02F577861E`. Fedora documents the COPR as an early testing runtime. [Fedora Shadow Stack change](https://fedoraproject.org/wiki/Changes/ShadowStack)

A separate disposable Arch guest diagnostic set only `GLIBC_TUNABLES=glibc.cpu.hwcaps=SHSTK` for each child. The marked process enabled and locked shadow stacks, and the opt-out stayed disabled. Setting only `glibc.cpu.x86_shstk=on` left the marked process disabled in that guest. The GNU glibc 2.43 and 2.44 release sources gate the active CET CPU feature bits behind `#if CET_ENABLED && 0` in `sysdeps/x86/cpu-features.c`, including when built with `--enable-cet`. [GNU libc default policy change](https://sourceware.org/pipermail/libc-alpha/2023-December/153581.html) [GNU libc tunables](https://sourceware.org/glibc/manual/latest/html_node/Hardware-Capability-Tunables.html)

The COPR run verifies the compiler output with a maintainer-provided default-on test loader. A production deployment still needs the actual supported distro loader and complete runtime to show the same result under their normal policy. The process test verifies userspace SHSTK. Linux userspace IBT remains an artifact property in this test. [Linux shadow-stack documentation](https://docs.kernel.org/arch/x86/shstk.html)

## Hosted Ubuntu packaging

The `portable-components` job completed successfully on GitHub-hosted Ubuntu 26.04 with glibc 2.43. It ran the same pinned Cargo component, `1.102.0-nightly (ae8f06eb4 2026-11-21)`, with the published Oracle 6 baseline compiler. The full signed `df75c16c` compiler and tools were tested separately in Canonical Ubuntu 26.04.1 userland. [Hosted smoke run](https://github.com/mitchellmachine/rustc-cet/actions/runs/46202701727)
