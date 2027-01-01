# Xperia in-call volume

The modem exchanges speech with the ADSP directly. PCM 13 exposes a UCM policy
sink so that Plasma can present a volume control. Its software mixer does not
attenuate the speech stream.

The session agent watches Pulse sink events during a live call. It accepts
one stereo platform sink on `[Out] Earpiece`, including when CallAudio has
switched the physical amplifiers to speaker mode. On activation, route change
or node replacement it sets the sink by numeric index. It ignores media and
Bluetooth sinks. Positive slider values map to eight bands. Zero or a muted
sink silences playback independently of microphone mute. Hanging up stops
the subscription before returning to HiFi. Only receiver and speaker levels
are saved in `$XDG_STATE_HOME/xperia-voice/levels.json` with defaults 2 and 4.

## Device trials

On health33 the first call showed the receiver enabled and the right amp off.
During the next call both amps were in SPK mode at PCM 377. The audio agent
reported 5 → 7 → 6 → 5 → 6 → 7 without an intervening mute, restart or route
change. The listener heard gaps during adjustment and found maximum volume
sufficient. After hangup the voice switch was off and HiFi restored both
channels to PCM 409.

The kernel sends VCPM CAL_KEYS through APM_CMD_SET_CFG on each live change to
Voice Call Volume. This was a candidate cause of the gaps. Health34 selects
DSP level 7 while both amplifiers are still off, before enabling the call.
Volume changes write only CS35L45 Digital PCM Volume on active channels.
The test curve uses 30, 24, 18, 12, 9, 6, 3 and 0 dB attenuation relative
to the previous call maximum of 377. These are experimental control settings,
not acoustic measurements or a reconstruction of Sony's curve. No boost,
analogue gain change or protection override is used for a volume event.

## Reproduction

From the repository root, run these tests with Python D-Bus and PyGObject
installed. The private Pulse test uses a synthetic sink with a simulated
UCM port. The other tests simulate the modem and amplifiers.

```sh
for test in route speaker callvolume callaudio-bus; do
    /usr/bin/python3 -IB "src/telephony/test-$test.py" || exit 1
done
dbus-run-session -- sh -ec 'export DBUS_SYSTEM_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS"; /usr/bin/python3 -IB src/telephony/test-duration.py'
bash src/telephony/test-pulse-private
```

The phone trials used a private boot-only overlay on an installed system.
The published installer and the previous release archives are unchanged.

## Xperia 1 V verification, 2027-01-01

On health34, the tester repeated the speakerphone volume adjustment and
reported no problems. The maximum matches the accepted health33 setting.
The phone booted with the overlay enabled, the agent active, slot B marked
successful and zero failed system units. This was a listening test on one
handset. The DSP reconfiguration explanation remains a hypothesis.
