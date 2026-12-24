"""Regenerate the fixed EQ coefficients from digital measurements."""
from math import comb, cos, pi, sumprod

# Single tones at 4,000 / 32,768, measured over the final half of each second.
tone_hz = [60, 150, 300, 700, 1000, 3000, 6000, 10000, 15000]
tone_db = [.73, 1.03, .46, .21, -.24, -.84, -1.52, -1.59, -2.30]
# Independent stereo noise at 1,000 units RMS. Cross-spectrum estimates
# from 60 non-overlapping 1,200-frame Hann windows, after settling.
noise_hz = [40, 80, 120, 200, 400, 800, 1400, 2400, 4000, 6000, 8000, 10000,
            12000, 16000, 20000, 22000]
noise_db = [2.12, 2.44, 2.89, 3.17, 2.66, 1.52, .64, -.27, -1.23, -1.85, -2.49,
            -2.48, -2.87, -3.2, -3.22, -3.21]


def design():
    # Give a tone twice the weight of a noise bin. Never target gain above 0 dB.
    hz = tone_hz * 2 + noise_hz
    target = [10 ** (min(level, 0) / 20) for level in tone_db * 2 + noise_db]
    offsets = range(-32, 33)
    filters = []
    for power in range(1, 10):
        width = 2 ** power
        kernel = [comb(width, width // 2 + i) if abs(i) <= width // 2 else 0
                  for i in offsets]
        total = sum(kernel)
        filters.append([tap / total for tap in kernel])
    # Solve for a nonnegative mixture of smoothing filters and the dry signal.
    response = []
    for freq in hz:
        wave = [cos(2 * pi * freq * i / 48000) for i in offsets]
        response.append([sumprod(wave, kernel) - 1 for kernel in filters])
    columns = list(zip(*response))
    scale = sum(sumprod(row, row) for row in response)
    weights = [0.] * len(filters)
    for _ in range(2000):
        errors = [goal - 1 - sumprod(row, weights) for goal, row in zip(target, response)]
        weights = [max(0., w + sumprod(col, errors) / scale)
                   for w, col in zip(weights, columns)]
    assert sum(weights) <= 1
    tail = [round(sumprod(weights, taps) * 32768) for taps in list(zip(*filters))[33:]]
    while tail and tail[-1] == 0:
        tail.pop()
    return [32768 - 2 * sum(tail), *tail]


if __name__ == '__main__':
    print(', '.join(map(str, design())))
