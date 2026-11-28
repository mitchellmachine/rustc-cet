//@ only-x86_64-unknown-linux-gnu
//@ needs-target-std

use run_make_support::{bare_rustc, cc, run_fail_with_args, run_with_args};

fn main() {
    bare_rustc()
        .edition("2024")
        .crate_type("staticlib")
        .opt_level("2")
        .input("frames.rs")
        .output("libframes.a")
        .run();

    cc().input("stack.c")
        .input("libframes.a")
        .args(&["-pthread", "-ldl", "-lm"])
        .out_exe("stack")
        .run();

    run_with_args("stack", &["fit"]).assert_stdout_contains("small Rust frame returned");
    run_fail_with_args("stack", &["guard"])
        .assert_exit_code(73)
        .assert_stdout_contains("stack probe faulted on the protected guard page");
}
