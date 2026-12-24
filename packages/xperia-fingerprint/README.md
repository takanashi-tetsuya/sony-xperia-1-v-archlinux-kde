# Xperia ET617 support for Plasma Mobile

This is the local XQ-DQ72 boot image component. It is not an Arch Linux ARM distribution package.

* [Build](../../src/p6/rebuild) from the local toolchain, pinned Sony sources, libfprint checkout, fprintd source archive, sysroots and vendor firmware. The proprietary trusted application stays outside this directory. This tree is not a standalone redistributable image.
* The ET617 HAL adapter, QTEE storage, secure time, Gatekeeper, fprintd progress patch and libfprint UFF transport are derived from the local denialwm/phonewave sources at 53b58311d41cd55fa8c701cf0da8bf9f18d883ef. See individual SPDX identifiers and the [original project notice](LICENSE). The project notice does not replace LGPL, GPL, firmware or vendor source license terms.
* Only the capacitive Xperia sensor is selected in the UFF platform table. The helper accepts the pinned sensor profile and executes its worker from the same read-only module tree. There is no display overlay or Denial session dependency. The unmodified fprintd package provides D-Bus activation, polkit rules, PAM and CLI tools. The daemon sees the private driver through its mount namespace. Preserve the group ID, state paths and storage checks during upgrades. The previous two binary hashes in base.sha256 are for historical comparison.
* KDE's unmodified Users KCM provides account password changes through AccountsService and fingerprint listing, addition and deletion through fprintd. The previous application, desktop entry and first-password tool are absent from dev79. Only the system settings module owns the list and capture flow.
* [KScreenLocker](https://invent.kde.org/plasma/kscreenlocker) still uses its KDE PAM policies. The existing fingerprint-specific timeout overlay is independent of the account password. Neither the enrollment dialog nor the hardware broker can unlock the session.

## Authorization on this test phone

During Enroll only, the root ET617 worker sends its fresh challenge to a root-only systemd socket. [The broker](authorize.c) checks the peer executable, local active seat and lock state. It forks an unprivileged [KPasswordDialog](kde-enroll-auth.cpp) for the single local Wayland session, with no inherited worker connection. Input is restricted to a private socket pair. The broker verifies the current account secret using kde PAM and obtains one Gatekeeper response for the worker. No raw fingerprint data enters the dialog. It does not modify the account password. Qt may keep temporary copies of entered data in memory. Core dumps are disabled.

The first hardware authorization on a fresh account creates a protected credential. On an existing legacy installation an authenticated update requires the old hardware PIN once and must retain the same hardware user ID. A later KDE password change updates the Linux account immediately. The next enrollment needs explicit resynchronization with the previous password. The hardware credential is never silently reset. The update can persist even if subsequent finger capture is cancelled. Do not reset the hardware store or discard the previous secret before verification.

Rebuild with `bash p6/rebuild N` from src. The widget and protocol tests use synthetic inputs. They do not test the real seat, touch keyboard, KDE polkit agent, Sony firmware or fingerprint recognition.
