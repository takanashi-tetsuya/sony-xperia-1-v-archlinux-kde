"""Synchronous lock-in estimator in ADC counts. No raw samples leave this process."""
import cmath
import math
import struct

BINS = tuple(range(400, 1650, 50)) + (1800, 2000, 2300, 2700, 3200, 3800)
WINDOW = 1920   # 40 ms at 48 kHz


def reference():
    # Periodic multisine, low crest factor, total digital peak <= 512.
    cycle = [sum(math.sin(math.tau*f*n/48000 - math.pi*k*(k-1)/len(BINS))
                 for k, f in enumerate(BINS)) for n in range(WINDOW)]
    peak = max(map(abs, cycle))
    return [round(v*512/peak) for v in cycle]


def burst(side):
    signal = reference()
    length = WINDOW * 8
    for start in range(0, length, 960):
        block = bytearray()
        for n in range(start, start + 960):
            value = round(signal[n % WINDOW]*min(1, n/960, (length-1-n)/960))
            block.extend(struct.pack('<hh', value if side == 1 else 0, value if side == 2 else 0))
        yield bytes(block)


def synchronized(data):
    if not data or len(data) % (WINDOW*8):
        raise ValueError('period size')
    pairs = [tuple(((x & 0xffffff) ^ 0x800000) - 0x800000 for x in frame)
             for frame in struct.iter_unpack('<II', data)]
    if max(max(abs(v), abs(i)) for v, i in pairs) >= 8388607:
        raise ValueError('saturation')
    chunks = [pairs[n:n+WINDOW] for n in range(0, len(pairs), WINDOW)]
    if len(chunks) < 10:
        raise ValueError('short acquisition')
    power = [sum(v*v for v, _ in chunk) for chunk in chunks]
    # Pick five adjacent plateau periods. Do not align V and I separately.
    begin = max(range(2, len(chunks)-6), key=lambda j: min(power[j:j+5]))
    if min(power[begin:begin+5]) <= 10 * max(power[0], power[-1]):
        raise ValueError('unresolved burst')
    result = []
    for f in BINS:
        basis = [cmath.exp(-1j*math.tau*f*n/48000)*(2/WINDOW) for n in range(WINDOW)]
        cross = vv = ii = 0
        for chunk in chunks[begin:begin+5]:
            u = sum(v*e for (v, _), e in zip(chunk, basis))
            a = sum(i*e for (_, i), e in zip(chunk, basis))
            cross += u*a.conjugate()
            vv += abs(u)**2
            ii += abs(a)**2
        if not vv or not ii:
            raise ValueError('missing monitor')
        z = cross/ii
        result.append([f, round(math.sqrt(vv/5), 2), round(math.sqrt(ii/5), 2),
                       round(z.real, 6), round(z.imag, 6), round(abs(cross)**2/(ii*vv), 6)])
    return result
