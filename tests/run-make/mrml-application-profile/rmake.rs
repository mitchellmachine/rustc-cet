//@ needs-llvm-components: x86

use std::fs;

use run_make_support::{bare_rustc, env_var, python_command, run, source_root};

fn main() {
    let target = env_var("TARGET");
    if !matches!(target.as_str(), "x86_64-unknown-linux-gnu" | "x86_64-pc-windows-gnullvm") {
        return;
    }

    let profile = |source: &str, name: &str| {
        let mut rustc = bare_rustc();
        rustc
            .edition("2024")
            .crate_type("bin")
            .target(&target)
            .arg("-Zmrml-application-profile")
            .input(source)
            .output(name);
        rustc
    };

    fs::write("safe.rs", "fn main() { println!(\"profile enabled\"); }").unwrap();
    let program = if target.contains("windows") { "app.exe" } else { "app" };
    profile("safe.rs", program).run();
    run(program).assert_stdout_contains("profile enabled");
    python_command()
        .arg("verify-artifact.py")
        .arg(source_root().join("src/etc/verify-mrml-application-profile.py"))
        .arg(program)
        .run();
    let report = fs::read_to_string(format!("{program}.mrml-profile.json")).unwrap();
    assert!(report.contains("\"profile\":\"mrml-application-v1\""));
    assert!(report.contains("\"versioned_service_imports\":null"));
    profile("safe.rs", program).run_fail().assert_stderr_contains("output already exists");

    fs::write("unsafe_block.rs", "fn main() { unsafe { let _ = 1; } }").unwrap();
    profile("unsafe_block.rs", "unsafe-bin").run_fail().assert_stderr_contains("unsafe-code");
    assert!(!fs::exists("unsafe-bin.mrml-profile.json").unwrap());

    fs::write(
        "expanded_macro.rs",
        "macro_rules! app { () => { unsafe { let _ = 1; } } } fn main() { app!(); }",
    )
    .unwrap();
    profile("expanded_macro.rs", "macro-bin").run_fail().assert_stderr_contains("unsafe-code");

    fs::write("ffi.rs", "unsafe extern \"C\" { safe fn app(); } fn main() {}").unwrap();
    profile("ffi.rs", "ffi-bin").run_fail().assert_stderr_contains("unsafe-code");

    profile("safe.rs", "override-bin")
        .arg("--cap-lints=allow")
        .run_fail()
        .assert_stderr_contains("unsupported MRML application profile command line");
    profile("safe.rs", "search-bin")
        .arg("-L.")
        .run_fail()
        .assert_stderr_contains("unsupported MRML application profile command line");

    bare_rustc().edition("2024").target(&target).input("unsafe_block.rs").output("ordinary").run();
    assert!(!fs::exists("ordinary.mrml-profile.json").unwrap());
}
