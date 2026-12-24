# Xperia 1 V audio for the Arch ARM boot image

This directory is the device layer for the local PDX234 build. Its installation rule is [src/p5/bundle](../../src/p5/bundle). It is not a standalone root filesystem or an Arch repository package.

* UCM resolves the Xperia card through both links created by [the root overlay](../../src/overlay). It needs the stock Arch alsa-ucm-conf codec sequences. The separate [voice module](../../src/voice/bundle) installs the matching mono DSP data and conditionally appends the Voice Call verb.
* The system service installs the user units before Plasma starts. Both sides must pass the existing CS35L45 protection sequence before the readiness file is created. Without it, the speaker and receiver remain unavailable. Do not create the marker manually. The local [ALSA speaker EQ](eq/pcm.c) is used when available. The old DAP plugin is no longer shipped. No device-specific calibration values belong here.
* [WirePlumber search paths](https://pipewire.pages.freedesktop.org/wireplumber/daemon/locations.html) are set only for its user service. Use the Arch main configuration and ALSA VM fragment by reference, plus the Xperia rules and the existing ModemManager call-policy exclusion. Keep user and administrator override directories ahead of this policy. If Arch adds other default fragments, review them before updating the base system.
* The profile limit applies only to the active internal speaker port. It reacts to Pulse events and preserves the channel ratio. It is not a hardware limiter. Do not remove the independent speaker protection gate.
* The speaker calibration, limiter, UCM and activation code derive from the local Xperia boot layer and Phonewave's MIT-licensed services/audio/pdx234 and services/audio/ucm. [BASE.sha256](BASE.sha256) identifies the original local files, including the fix for restored preload state. [LICENSE](LICENSE) retains the upstream notice. The calibration tests derive from Phonewave 53b58311d41cd55fa8c701cf0da8bf9f18d883ef. This license does not cover vendor DSP data or Dolby binaries.

## Host voice profile tools

[voicegen](voicegen/) contains the MIT sources from
[Phonewave 53b58311](https://github.com/denialwm/phonewave/tree/53b58311d41cd55fa8c701cf0da8bf9f18d883ef/services/audio/voicegen).
The Makefile only compiles the generator and DSP simulator. The
[build script](../../src/voice/build-host) exports the pinned AudioReach graph
services commit into a fresh private directory. Run `bash src/voice/build-host --check`
from the project root to compare the resulting profile with the boot input.
Without `--check`, a validated mono profile replaces that input. Keep the
original Sony ACDB and all derived profiles local.

## Native speaker EQ

The 48 kHz stereo S16_LE plugin is a static approximation to the digital output of the old playback path. It uses 27 symmetric, nonnegative Q15 taps per channel, with a sum of 32768. There is no gain above unity, no crossfeed and no external process. Its group delay is 13 frames. Reopening a stream resets the filter. The old per-user and system opt-out markers still disable processing on prepare. Rates other than 48 kHz pass through. This is independent of the amp protection gate, the call PCM and the headphone path.

Run `python3 eq/design.py` with Python 3.12 or later to regenerate the constants from measurements. The build uses the constants directly and needs ALSA development headers, aplay, and the pinned Arch ARM alsa-lib archive. [test.py](eq/test.py) sends synthetic audio only to an ALSA file slave backed by null. The 11 extra frequencies were excluded from the fit. No part of this filter implements the original adaptive loudness, room or surround algorithms.
