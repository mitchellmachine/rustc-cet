#![no_std]
#![no_main]

use core::hint::black_box;
use core::panic::PanicInfo;

#[inline(never)]
#[unsafe(no_mangle)]
pub extern "C" fn mrml_kcfi_increment(value: u64) -> u64 {
    value.wrapping_add(1)
}

#[inline(never)]
#[unsafe(no_mangle)]
pub extern "C" fn mrml_kcfi_indirect(f: extern "C" fn(u64) -> u64, value: u64) -> u64 {
    f(value)
}

#[unsafe(no_mangle)]
pub extern "C" fn main() -> i32 {
    let target = black_box(mrml_kcfi_increment as extern "C" fn(u64) -> u64);
    i32::from(mrml_kcfi_indirect(target, 41) != 42)
}

#[panic_handler]
fn panic(_: &PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop();
    }
}
