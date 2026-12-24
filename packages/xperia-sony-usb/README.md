# Sony USB Viewfinder for Plasma Mobile

This is the local source for the external camera monitor in the Arch root overlay.
It comes from `denial-apps` commit `b6be692e7cb969767bf442bb25c5ca2b80d8d0c5`,
directory `apps/sony-usb`. The original GPL-2.0-only license is included.
The desktop ID is `org.xperia.SonyUSB` and the installation directory is
`/usr/local/lib/xperia/sony-usb`. The internal camera recorder is separate.

From the project root, run the following to test and stage the viewer in
a new directory without installing it on the host.

```bash
out=$(mktemp -d)
bash src/platform/build-viewfinder "$out"
```

The host needs Wayland development headers, wayland-scanner, stable protocol
XML files, the TurboJPEG runtime and the AArch64 cross compiler. The script
checks hashes and signatures for the target headers and libraries in the
local ALARM snapshot. It runs the Python suite and synthetic frame tests
for three resolutions and five pixel formats before checking the ARM64 ELF.
These tests do not exercise a USB device.

On the phone, connect one camera in USB Streaming mode to an unlocked
session and launch the viewer. Tap the middle to rotate the preview or
the top to leave. Reopen after changing the camera output mode.
