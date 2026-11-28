#![no_std]
#![no_main]
#![feature(no_core)]
#![no_core]

extern crate minicore;

#[unsafe(no_mangle)]
pub extern "C" fn mainCRTStartup() -> u32 {
    42
}
