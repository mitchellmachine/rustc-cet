//@ only-x86_64-pc-windows-gnullvm

use run_make_support::{bare_rustc, llvm_readobj, run};

fn main() {
    for (name, flags, cet) in [
        ("default", &[][..], true),
        ("no-cet", &["-Zcf-protection=none"][..], false),
        ("no-lld", &["-Zunstable-options", "-Clinker-features=-lld"][..], false),
    ] {
        let executable = format!("{name}.exe");
        bare_rustc().input("main.rs").edition("2024").args(flags).output(&executable).run();
        run(&executable).assert_stdout_contains("native gnullvm");
        let debug = llvm_readobj().arg("--coff-debug-directory").input(&executable).run();
        assert_eq!(debug.stdout_utf8().contains("IMAGE_DLL_CHARACTERISTICS_EX_CET_COMPAT"), cet);
    }
}
