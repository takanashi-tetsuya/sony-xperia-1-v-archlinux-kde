# Xperia SIM1 IMS helper

This local Rust program supplies the IMS connection used by the XQ-DQ72 with
the Sony 67.2.A.3.178 modem software on the Plasma Mobile test image. It runs
beside ModemManager. Plasma Dialer and the KDE daemons own call control, while
the session audio agent follows ModemManager to drive the Xperia DSP.

The six protocol modules listed in UPSTREAM.sha256 are adapted from the MIT
licensed Phonewave dmail sources in the local sync-1218 snapshot. The hashes
identify the original files before editing. Retain LICENSE when distributing
copies. No installed Phonewave daemon, dmail client, or dmail IPC is required.
This component contains no Sony firmware.

## Boundaries

* The service waits for primary GW on SIM1, then checks home registration,
  packet attachment and the IMS profile before configuring DPM and QMAP.
* The embedded IPA endpoint, pipes, multiplexers and IMS profile 3 are specific
  to this integration. The service uses the dedicated IMS bearer and temporary
  voice preference. It does not configure a general Internet APN, DNS or a
  default route. Initial checks do not guarantee behavior during roaming,
  hot swap or a network handover.
* NetworkManager may remove the IMS rmnet interface on its first QMAP setup.
  The helper watches RTMGRP_LINK and rechecks after 650 ms. If its link is
  missing, it recreates the same mux, local IPv6 address and UDP listener,
  without tearing down the WDS clients or taking over Internet routing.
* The service needs QRTR, the
  Sony firmware prerequisites and the paired kernel. Do not run alongside
  another IMS connection manager. No emergency service certification.
* From the repository’s src directory run bash ../packages/xperia-ims/build for offline
  tests and cross compilation. The cached crates and aarch64-linux-gnu-gcc
  must be available. telephony/bundle installs the binary, license, readiness
  check and service into the boot image. The immutable userspace is under
  /usr/lib/modules/%v. Hiding this directory will also hide the service.
* Check systemctl status xperia-ims and journalctl -b -u xperia-ims. Verify
  registration, voice availability and access technology through IMSA on the
  primary subscription. An exported Voice interface alone proves none of them.
