#![no_std]

#[cfg(global_assembly)]
core::arch::global_asm!(".globl handwritten", "handwritten:", "ret");

#[cfg(naked_function)]
#[unsafe(naked)]
pub extern "C" fn handwritten() {
    core::arch::naked_asm!("ret");
}

#[unsafe(no_mangle)]
pub extern "C" fn rust_entry() -> u32 {
    #[cfg(memory_barrier)]
    core::hint::black_box(());
    #[cfg(inline_assembly)]
    unsafe {
        core::arch::asm!("nop", options(nomem, nostack, preserves_flags));
    }
    42
}
