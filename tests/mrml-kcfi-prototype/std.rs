use std::hint::black_box;

#[unsafe(no_mangle)]
#[inline(never)]
pub extern "C" fn mrml_kcfi_increment(value: u64) -> u64 {
    value.wrapping_add(1)
}

#[unsafe(no_mangle)]
#[inline(never)]
pub extern "C" fn mrml_kcfi_indirect(f: extern "C" fn(u64) -> u64, value: u64) -> u64 {
    f(value)
}

fn main() {
    let f = black_box(mrml_kcfi_increment as extern "C" fn(u64) -> u64);
    let child = std::thread::spawn(move || mrml_kcfi_indirect(f, 41));
    assert_eq!(child.join().unwrap(), 42);
    assert!(std::env::current_dir().unwrap().is_dir());
    assert!(std::time::SystemTime::now() >= std::time::UNIX_EPOCH);
    println!("full std startup and worker returned 42");
}
