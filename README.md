# Sony Xperia 1 V for Arch Linux with KDE

An independent, experimental **Arch Linux ARM** port running **KDE Plasma Mobile** on the Sony Xperia 1 V (XQ-DQ72, `pdx234`, Snapdragon 8 Gen 2 / SM8550). The reference phone uses the Taiwanese 67.2.A.3.178 firmware base and a 7.3.7-pdx234-p0 kernel.

**Experimental desktop installer [0.0.1](release/0.0.1/)** · [Earlier source preview](https://github.com/takanashi-tetsuya/sony-xperia-1-v-archlinux-kde/releases/tag/v0.1.0-preview.1) · [Hardware status](STATUS.md) · [Build and test](docs/BUILD.md) · [Local firmware](firmware/README.md) · [Provenance](NOTICE.md)

[0.0.1 installation guide / 刷機說明](release/0.0.1/) · [Downloads](https://github.com/takanashi-tetsuya/sony-xperia-1-v-archlinux-kde/releases/tag/0.0.1)

**0.0.1 是實驗性桌面安裝版，只供 XQ-DQ72 512 GB TW 67.2.A.3.178。安裝會清除兩槽共用的 userdata。** 執行一次 `./install.sh`，程式會下載系統並從原廠 Android 自動取得九個檔案。無需自行提取。這個刷機包尚未完成實機全新安裝驗證，不含行動通訊、喇叭、指紋或內建相機支援。

**Experimental desktop installation only. Erases shared userdata.** Read the device and B-slot restrictions before starting. No cellular service, speaker output, fingerprint support or internal cameras in the downloadable desktop package. Its first boot still needs device testing.

## Development results on the reference phone (separate from 0.0.1)

| Area | Evidence from development builds |
| --- | --- |
| Desktop | Plasma Login, KWallet, gestures, rotation, touch and a 1644 × 3840 panel tested at 120 Hz. One earlier build showed full-screen corruption. |
| Calls | Plasma Dialer with ModemManager and a separate IMS helper. SIM1 outbound and incoming VoLTE calls passed with two-way earpiece audio. Speakerphone still needs work. |
| Messaging and data | Spacebar SMS send/receive and local mobile data tested. SMS delivery was delayed in some runs. |
| Device services | Fingerprint unlock, short haptic pulses, ZRAM, RTC handling and slot confirmation tested across different builds. |
| Power and wireless | Wi-Fi can connect and switch between saved networks. Long suspend, occasional black screens and reconnect failures remain open. |
| Audio | Stereo output and voltage/current monitoring tested under factory protection. The [speaker model](packages/xperia-audio/feedback/README.md) runs offline. |

These results come from multiple lab images. No certification for emergency calls or daily-driver reliability. The repository does not contain a complete system image. Do not flash a DTB as a boot image.

## Start here

```sh
git clone https://github.com/takanashi-tetsuya/sony-xperia-1-v-archlinux-kde.git
cd sony-xperia-1-v-archlinux-kde
./tools/check-host
```

The default checks use Python 3.11+ and a host C compiler. They need no phone, firmware, root access or external network. See [Build and test](docs/BUILD.md) for Rust, synthetic USB video tests and the ARM64 device tree.

## Source map

* [Kernel and device tree](patches/) and [boot overlays](src/boot/). The separate mainline DTS patch targets a different kernel.
* [Arch packaging](packages/), [platform helpers](src/platform/), [Plasma session](src/session/), [Wi-Fi integration](src/wlan/) and [Plasma NM packaging](packages/plasma-nm/).
* [QMS launcher](qcom-qms-compat/), [IMS](packages/xperia-ims/), [telephony](src/telephony/), [voice routing](src/voice/) and [audio](packages/xperia-audio/).
* [Fingerprint](packages/xperia-fingerprint/), [haptics](packages/xperia-haptics/rom/), [NFC and shutter](packages/pdx234-peripherals/), [camera](packages/xperia-camera/) and [USB viewfinder](packages/xperia-sony-usb/).

Please report the model, firmware base, kernel revision, steps and observed behavior. Remove phone numbers, network identifiers, credentials, keys, biometric data and raw vendor files before sharing logs. This is a community project with no manufacturer or distribution endorsement.
