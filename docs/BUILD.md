# Building and checking source components

For the experimental flash package, see the separate [0.0.1 maintainer notes](../release/0.0.1/BUILD.md). The source preview targets Linux hosts. It has three independent entry points. None connects to the phone or writes a partition.

## Host checks

```sh
./tools/check-host
./tools/check-host --full
```

The first command runs platform, NFC, haptics, speaker and USB viewer tests with a C compiler and Python 3.11+. The second adds Cargo tests for the IMS and camera code plus the synthetic C viewer tests. Install Rust 1.89+ with Cargo, make, a C toolchain, Wayland development headers and scanner, wayland-protocols and libturbojpeg development files. Cargo may need to download locked crates on first use. Set `CARGO_NET_OFFLINE=true` when using a populated cache.

## Build the device tree

Install Git, tar, patch, GNU make, Python, an AArch64 GNU cross compiler, the normal Linux kernel host build dependencies including bison, flex, bc and OpenSSL headers, and allow several GiB of scratch space. Run from the repository root.

```sh
mkdir -p build
git init -q build/linux-perpetua
git -C build/linux-perpetua fetch --depth=1 https://github.com/denialwm/linux-perpetua.git 3f760a0959937f11f4a8e52587633eee51fa2f71
./tools/build-dtb build/linux-perpetua
sha256sum -c patches/dtb.sha256
```

The build checks the complete patched Git tree using a temporary index, unpacks sources into a new temporary directory and applies the fingerprint, PCIe and ROM haptics changes from [src/boot](../src/boot/). The standalone [DTS](../patches/sm8550-sony-xperia-yodo-pdx234.dts) matches the port before those five overlays. The [DTB checksum](../patches/dtb.sha256) was reproduced with the lab toolchain (GCC 15.3.0). Compiler and device tree compiler changes can affect the bytes. Inspect any mismatch. This DTB is only one input to a complete boot image.

## Verify the other two changes

If you have local clones containing the base commits in [the provenance table](../NOTICE.md), these commands check the result without switching branches. The mainline device tree series is separate from the Linux Perpetua patch.

```sh
./tools/check-patch linux-mainline-dts /path/to/qcom-linux
./tools/check-patch plasma-nm /path/to/plasma-nm
```

For NFC, the camera key and the trace configuration, see [peripheral prerequisites](../packages/pdx234-peripherals/README.md). Use a dedicated clean checkout at `a9bd7410e2014ff40de48981fc8d0af329cb2725` for `KERNEL_SRC`. The ABI build in `src/stock/kernel` requires the matching toolchain and configuration. It intentionally omits the initramfs and boot firmware. It must not be flashed.

## Full-system limitations

The [local stock tool](../firmware/README.md) verifies a subset of inputs. The archived integration scripts under `src/` document a laboratory environment. They assume specific root trees, package databases, ABI locks, prior outputs and target devices. Private camera mode tables, the Cirrus reconstruction workspace, voice graph data, the lab transport, paired credentials and full-image orchestrator have been excluded. Some scripts reference those excluded files. Do not run the root installation, migration or image scripts on your workstation or phone. No clean-machine whole-system build or upgrade is supported by this release.
