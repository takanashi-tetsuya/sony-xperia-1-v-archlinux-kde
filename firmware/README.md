# Firmware for XQ-DQ72

The reference phone is a Sony Xperia 1 V, Customized TW, Android 15 build **67.2.A.3.178**. Other models and regions are untested. Keep original images and extracted files on your own machine. These tools never access a phone.

## Verify a local copy

Use three original files from your own matching Sony firmware distribution. The full SHA-256 values and partition extents are pinned in [local.py](local.py). The reader rejects mismatched files before decoding them. It requires Linux, Python 3.11+, liblz4.so.1, debugfs from e2fsprogs, and about 3 GiB of temporary space.

```text
bluetooth_X-FLASH-ALL-25B1.sin
modem_X-FLASH-ALL-25B1.sin
super_X-FLASH-ALL-25B1.sin
```

From the repository root, run these commands as a regular user. Omit `--save` for a verification-only run. The second command requires the results of the first.

```sh
python3 -IB firmware/local.py /path/to/XQ-DQ72_Customized_TW_67.2.A.3.178 --save
python3 -IB firmware/stage.py
```

* [15 vendor files](vendor.sha256) and [83 modem files](modem.sha256) are checked individually. The output is under `build/local-stock/vendor/`. The scripts refuse to replace existing output directories.
* The second step reproduces 11 of 17 entries in the [clean166 boot firmware inventory](boot-files.sha256). It creates the WCN7850 board container, generates the trace configuration and verifies each output in `build/firmware-review/`. This directory is incomplete. Do not install it on a phone.
* The two CS35L45 programs and two channel-specific tuning files stay out of the staging output. The factory tuning files have different hashes from the lab image. The other two missing files are the playback and voice topologies. Do not substitute one speaker's tuning for the other, remove the protection gate or run the offline model as a limiter.
* The kernel build also needs the matching Sony GPU zap image. The local reader verifies it separately. The generic distribution package alone cannot supply all Xperia inputs.

## Other dependencies

| Component | Local source and integrity checks |
| --- | --- |
| Audio | The reference ACDB under `vendor/etc/acdbdata/kalama_qrd/Sony_acdb_cal.acdb` has SHA-256 `a007c6696d298f6ee180cd1322b226e95d3601f78413fcada61cfaee50135e22`. Use your own stock vendor filesystem. The per-device calibration must stay on the phone. |
| Modem | Use the same Android build's raw ext4 vendor, system and system_ext images with [QMS](../qcom-qms-compat/README.md). Its [input digests](../qcom-qms-compat/tools/sony.sha256) are separate from the [radio dependencies](../packages/xperia-radio/README.md). No factory partitions are published. |
| ET617 | The Egis trusted application is checked by the local reader. The [HAL source list](../packages/xperia-fingerprint/services/fingerprint/egis/hal/sony.sha256) refers to a separate matching Sony source tree. See [fingerprint notes](../packages/xperia-fingerprint/README.md). |
| Droidloom | [Original component versions](../src/release/legacy.lock) and [upstream](https://github.com/denialwm/droidloom). The Android base and runtime are external dependencies. |
| Distribution firmware | [Arch Linux ARM package pin](arch.sha256). The signed upstream archive is separate from the port. See [linux-firmware WHENCE](https://gitlab.com/kernel-firmware/linux-firmware/-/blob/main/WHENCE) for component terms. Only use appropriate firmware with the intended hardware. |

The 17-file inventory only covers the firmware directory of one build. It excludes modules, the kernel, external Android partitions, userspace libraries and all private test material. Dolby DAP was removed in dev143. No Dolby library is needed for the current speaker EQ.

## Distribution packages and original signatures

The [source preview release](https://github.com/takanashi-tetsuya/sony-xperia-1-v-archlinux-kde/releases/tag/v0.1.0-preview.1) provides unmodified Arch Linux ARM `linux-firmware-qcom` and `linux-firmware-whence` version **20261124-1**, their detached signatures and notices. These are original distribution archives. They have not been repacked or installed as an upgrade on the reference phone. Use the included terms and notices. The binaries covered by LICENSE.qcom are intended for platforms incorporating the vendor's chipsets.

In a directory containing the downloaded archives and signatures, use a pre-existing trusted Arch Linux ARM keyring. The build system signature verified here was `68B3537F39A313B3E574D06777193F152BDBE6A6`.

```sh
sha256sum -c /path/to/repository/firmware/arch.sha256
for archive in linux-firmware-{qcom,whence}-20261124-1-any.pkg.tar.xz; do
    gpgv --keyring /usr/share/pacman/keyrings/archlinuxarm.gpg "$archive.sig" "$archive" || exit 1
done
```

The qcom package declares an additional [linux-firmware-atheros dependency](https://mirrors.tuna.tsinghua.edu.cn/archlinuxarm/aarch64/core/). It is not mirrored here. The comparison used [this exact archive](arch-external.sha256). If it is still present on the rolling mirror, retrieve the file and its signature locally using the same verification procedure. Do not substitute a later version when reproducing these results.

| File in the distribution archives | Compared with the Sony build |
| --- | --- |
| qcom/a740_sqe.fw and qcom/gmu_gen70200.bin | Exact matches for both hashes in vendor.sha256 |
| qcom/sm8550/a740_zap.mbn | Different. The Sony input is vendor/firmware/a740_zap.mbn |
| ath12k/WCN7850/hw2.0/amss.bin and m3.bin | Different. Use the Sony kiwi inputs and the checked board container |
| qca/hmtbtfw20.tlv | Different. The board also needs the matching hmtnv20.b31 |

Verify the Sony files independently. An archive signature verifies its provenance, not compatibility with this device. Do not install a partial distribution upgrade to obtain these files.

To repeat the archive and member comparisons with Python 3.11+ and gpgv, run the following from the project root. Add `--include-external` only when the separate Atheros archive and signature are in the same directory.

```sh
tools/check-archives /path/to/downloads --keyring /path/to/trusted/archlinuxarm.gpg
```
