"""Exercise the actual ALSA plugin with a temporary file slave, never hardware."""
from array import array
from pathlib import Path
import math
import os
import subprocess
import sys
import tempfile


def render(source, rate=48000, bypass=False):
    with tempfile.TemporaryDirectory() as work:
        home = Path(work)
        if bypass:
            (home / '.config').mkdir()
            (home / '.config/pdx234-dap-off').touch()
        conf = home / 'alsa.conf'
        target = home / 'output.raw'
        conf.write_text(f'''pcm_type.xperia_eq.lib "{Path(sys.argv[1]).resolve()}"
pcm.speaker {{
    type xperia_eq
    slave.pcm {{
        type file
        slave.pcm {{ type null }}
        file "{target}"
        format "raw"
    }}
}}
''')
        subprocess.run(['aplay', '-q', '-D', 'speaker', '-t', 'raw', '-r', str(rate),
                        '-f', 'S16_LE', '-c', '2', '--period-size=257', '--buffer-size=1028'],
                       input=source.tobytes(), check=True, timeout=10,
                       env=dict(os.environ, HOME=work, ALSA_CONFIG_PATH=str(conf)))
        result = array('h', target.read_bytes())
        assert len(result) >= len(source)
        return result[:len(source)]


# A full-scale impulse crosses a period boundary. Derive the FIR from playback.
x = array('h', [0]) * 8192
x[512] = -32768
y = render(x)
h = [-v for v in y[512:512+54:2]]
assert not any(y[1::2]) and not any(y[:512]) and not any(y[566:])
assert min(h) >= 0 and sum(h) == 32768 and h == h[::-1] and h[13] == max(h)
assert render(x, bypass=True) == x and render(x, 44100) == x

# Clipping, independent channels and history across ALSA periods.
x = array('h', [32767, -32768]) * 2048
x.extend([0, 0] * 2048)
y = render(x)
assert y[52:4096] == x[52:4096] and not any(y[4148:])
assert all(v >= 0 for v in y[::2]) and all(v <= 0 for v in y[1::2])

# Reference steady-state gain in dB, measured at the output of the old bridge.
reference = {60: .73, 150: 1.03, 300: .46, 700: .21, 1000: -.24,
             3000: -.84, 6000: -1.52, 10000: -1.59, 15000: -2.30}
errors = []
for freq, level in reference.items():
    gain = sum(w * math.cos(2 * math.pi * freq * (i - 13) / 48000)
               for i, w in enumerate(h)) / 32768
    assert 0 < gain <= 1
    errors.append(abs(20 * math.log10(gain) - level))
assert max(errors) < 1.1
print(f'Speaker FIR: delay 13 frames, peak bounded, nine reference tones max error {max(errors):.2f} dB')

# Additional frequencies excluded from fitting. Compare the actual rendered
# second halves of one-second, dual-mono tones with the reference output.
held_out = {90: .965, 240: .773, 500: .510, 800: .007, 1500: -.441, 2000: -.951,
            4000: -.881, 5000: -1.355, 8000: -1.711, 12000: -2.175, 16000: -4.325}
tones = array('h')
for freq in held_out:
    for i in range(48000):
        value = round(4000 * math.sin(2 * math.pi * freq * i / 48000))
        tones.extend((value, value))
rendered = render(tones)
errors = []
for i, level in enumerate(held_out.values()):
    section = slice(i * 96000 + 48000, (i + 1) * 96000)
    ratio = sum(v*v for v in rendered[section]) / sum(v*v for v in tones[section])
    errors.append(abs(10 * math.log10(ratio) - level))
assert max(errors) < 1.6
print(f'Eleven held-out tones max error {max(errors):.3f} dB')
