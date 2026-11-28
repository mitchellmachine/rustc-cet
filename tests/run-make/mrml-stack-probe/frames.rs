#[unsafe(no_mangle)]
pub extern "C" fn mrml_frame_fit() {
    let mut frame = [0u8; 32 * 1024];
    std::hint::black_box(&mut frame);
}

#[unsafe(no_mangle)]
pub extern "C" fn mrml_frame_overflow() {
    let mut frame = [0u8; 192 * 1024];
    std::hint::black_box(&mut frame);
}
