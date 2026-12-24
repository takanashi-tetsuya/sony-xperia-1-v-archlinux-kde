// SPDX-License-Identifier: MIT
//! Process-local camera backend. fd 0 is a private SOCK_SEQPACKET peer
//! inherited from the calling Qt or GTK application. No listening socket.
mod camera;
mod device;
mod gpu;
mod isp;
mod media;
mod photo;
mod profile;
mod proto;
mod session;
mod v4l2;

use std::os::fd::{FromRawFd, OwnedFd};
fn main() -> std::io::Result<()> {
    let mut ty: libc::c_int = 0;
    let mut size = std::mem::size_of_val(&ty) as libc::socklen_t;
    // SAFETY: writable int and matching size. Never open cameras without
    // a valid private transport from the launcher.
    let rc = unsafe {
        libc::getsockopt(
            0,
            libc::SOL_SOCKET,
            libc::SO_TYPE,
            std::ptr::addr_of_mut!(ty).cast(),
            &mut size,
        )
    };
    if rc != 0 || ty != libc::SOCK_SEQPACKET || !camera::xperia() {
        return Err(std::io::Error::other(
            "expected a PDX234 application socket",
        ));
    }
    // SAFETY: duplicate stdin into an owned descriptor with close-on-exec.
    let fd = unsafe { libc::fcntl(0, libc::F_DUPFD_CLOEXEC, 3) };
    if fd < 0 {
        return Err(std::io::Error::last_os_error());
    }
    // Allow the outgoing client to release the media graph when switching
    // lenses. A lock on our own executable needs no writable lock directory.
    let lease = std::fs::File::open("/proc/self/exe")?;
    let deadline = std::time::Instant::now() + std::time::Duration::from_secs(6);
    loop {
        match lease.try_lock() {
            Ok(()) => break,
            Err(std::fs::TryLockError::WouldBlock) if std::time::Instant::now() < deadline => {
                std::thread::sleep(std::time::Duration::from_millis(20))
            }
            Err(e) => return Err(e.into()),
        }
    }
    let elapsed = std::time::Instant::now();
    session::serve(unsafe { OwnedFd::from_raw_fd(fd) });
    eprintln!(
        "xperia-camera: session released after {} ms",
        elapsed.elapsed().as_millis()
    );
    Ok(())
}
