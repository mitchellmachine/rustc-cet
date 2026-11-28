#[cfg(not(all(target_arch = "x86_64", target_os = "linux", target_env = "gnu", sanitize = "kcfi")))]
use super::weak;

pub(crate) macro syscall {
    (
        fn $name:ident($($param:ident : $t:ty),* $(,)?) -> $ret:ty;
    ) => (
        unsafe fn $name($($param: $t),*) -> $ret {
            // On the supported KCFI profile, the glibc weak symbols carry no KCFI
            // type information. Use the existing direct syscall path there.
            #[cfg(not(all(target_arch = "x86_64", target_os = "linux", target_env = "gnu", sanitize = "kcfi")))]
            {
                weak!(fn $name($($param: $t),*) -> $ret;);

                // Prefer libc when available to retain LD_PRELOAD interposition.
                if let Some(fun) = $name.get() {
                    return unsafe { fun($($param),*) };
                }
            }
            unsafe { libc::syscall(libc::${concat(SYS_, $name)}, $($param),*) as $ret }
        }
    )
}
