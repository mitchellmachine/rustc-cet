//@ needs-llvm-components: x86
//@ needs-rust-lld

use run_make_support::{bare_rustc, llvm_objdump, llvm_readobj, rustc_minicore};

fn check(target: &str, link_args: &[&str], link_opt_out: &str) {
    rustc_minicore().target(target).arg("-Cpanic=abort").output("libminicore.rlib").run();

    for (args, ibt, shadow_stack) in [
        (&[][..], true, true),
        (&["-Zcf-protection=none"][..], false, false),
        (&["-Zcf-protection=branch"][..], true, false),
        (&["-Zcf-protection=return"][..], false, true),
        (&[link_opt_out][..], true, false),
    ] {
        bare_rustc()
            .input("entry.rs")
            .edition("2024")
            .target(target)
            .extern_("minicore", "libminicore.rlib")
            .arg("-Cpanic=abort")
            .arg("-Zunstable-options")
            .args(link_args)
            .args(args)
            .output("smoke.exe")
            .run();

        let disassembly = llvm_objdump().disassemble().input("smoke.exe").run();
        assert_eq!(disassembly.stdout_utf8().contains("endbr64"), ibt, "{target} {args:?}");
        let debug = llvm_readobj().arg("--coff-debug-directory").input("smoke.exe").run();
        assert_eq!(
            debug.stdout_utf8().contains("IMAGE_DLL_CHARACTERISTICS_EX_CET_COMPAT"),
            shadow_stack,
            "{target} {args:?}",
        );
    }
}

fn main() {
    check(
        "x86_64-pc-windows-msvc",
        &[
            "-Clinker-flavor=msvc-lld",
            "-Clink-arg=/entry:mainCRTStartup",
            "-Clink-arg=/subsystem:console",
            "-Clink-arg=/nodefaultlib",
        ],
        "-Clink-arg=/CETCOMPAT:NO",
    );

    for library in ["mingw32", "mingwex", "msvcrt", "kernel32", "user32", "unwind"] {
        std::fs::write(format!("lib{library}.a"), b"!<arch>\n").unwrap();
    }
    check(
        "x86_64-pc-windows-gnullvm",
        &[
            "-Clinker=rust-lld",
            "-Ctarget-feature=+crt-static",
            "-Clink-self-contained=no",
            "-Lnative=.",
            "-Clink-arg=--entry=mainCRTStartup",
            "-Clink-arg=--subsystem=console",
        ],
        "-Clink-arg=--Xlink=/CETCOMPAT:NO",
    );
}
