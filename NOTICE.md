# Source provenance and redistribution boundaries

This is a new, curated history of the Xperia 1 V port, exported on 2026-12-24. The local development baseline was `plasma-pdx234` at `9fd0add6ee19afab486a79de26031d48f9212f79`. The preview adds a standalone DTB build, patch checks and a local firmware reader. It excludes private build inputs, phone data and development credentials. Existing component licenses and author notices remain in force. No single license is asserted for the whole repository. Files without an applicable license have no additional redistribution grant here.

| Source | Base commit | Result commit |
| --- | --- | --- |
| [Linux Perpetua](https://github.com/denialwm/linux-perpetua) | `3f760a0959937f11f4a8e52587633eee51fa2f71` | `a9bd7410e2014ff40de48981fc8d0af329cb2725` |
| [Qualcomm Linux tree](https://git.kernel.org/pub/scm/linux/kernel/git/qcom/linux.git/) | `457855803966543b2fa0d6407e87df50820ec572` | `73ba57de78896356c463464e70a5bc35dada9988` (local series) |
| [Plasma NM](https://invent.kde.org/plasma/plasma-nm) | `2449f28249c3cfa57edb7e5b2920faedf4b8edf8` | `02060cc5820761e3fda1ead30cf35f2b7ffb7c7d` (local change) |

* Linux patches include the PDX234 board, touchscreen, panel, power, multimedia, radio and peripheral changes. See file SPDX identifiers, [license texts](LICENSES/) and upstream notices. The device tree changes and mobile Wi-Fi foreground scan fix are supplied as source diffs. Inclusion here does not imply upstream acceptance.
* [QMS compatibility](qcom-qms-compat/) was imported at `9280e232e23cb46cb94284d60bb83e39ee7728b4`. Its MIT license covers the launcher and tools. It does not cover Sony binaries.
* [Phonewave](https://github.com/denialwm/phonewave) contributors provided code used in audio, camera, fingerprint, radio, sensor, FastRPC and other services. See component notices and the camera and IMS `UPSTREAM.sha256` files. Camera source was compared with `82df0a0` and IMS with the local sync-1218 dmail snapshot. The transport and helpers have Xperia-specific adaptations.
* The [USB camera viewer](packages/xperia-sony-usb/) corresponds to denial-apps `b6be692e`, under its included GPLv2 license. See the [recording app notice](src/p4/LICENSE.md) for other denial-apps sources, and individual KDE and third-party notices for their terms.
* The Sony container reader and wireless board packaging derive from [the earlier local installer](https://github.com/takanashi-tetsuya/denial-pdx234/tree/274f101a186b071956cc31b5f142b3dce678ef8c/local). Here they operate offline, verify a reduced input set and parse the modem FAT directory. The [0.0.1 installation tool](release/0.0.1/) adapts the USB and Fastboot checks from that project. See its [component sources and scope](release/0.0.1/BUILD.md).
* The [firmware manifest](firmware/) lists separate inputs. Distribution firmware, Sony files, factory coefficients, proprietary libraries and credentials are outside the source licenses. Preserve each original package's license and notices.
