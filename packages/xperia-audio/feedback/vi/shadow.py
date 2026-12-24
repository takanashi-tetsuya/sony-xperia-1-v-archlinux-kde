"""Offline small-signal model. No ALSA, GPIO, firmware or calibrated limits.

The only reference is one short protected burst on each side. This code reports
a replay gain relative to that observation, never permission to energize a load.
"""
from dataclasses import dataclass
import json
import math
from pathlib import Path

from .fit import fit, error, response
from .spectrum import BINS


def observations(rows):
    if tuple(r[0] for r in rows) != BINS:
        raise ValueError("missing, duplicated or out-of-band bin")
    result = []
    for row in rows:
        if len(row) != 6 or not all(math.isfinite(x) for x in row):
            raise ValueError("invalid feedback")
        f, v, i, re, im, coherence = row
        if not 0.99 <= coherence <= 1 or not 0 < v < 8388607 or not 0 < i < 8388607:
            raise ValueError("unreliable monitors")
        z = complex(re, im)
        if re <= 0 or abs(abs(z)*i/v - math.sqrt(coherence)) > .01:
            raise ValueError("inconsistent monitors")
        result.append((f, z))
    return result


@dataclass(frozen=True)
class Bounds:
    excursion_proxy: float  # sum of peak motional voltage / angular frequency
    loss_proxy: float       # estimated series resistance times mean square current
    peak_proxy: float       # upper bound for voltage in the observed bins


def bounds(model, rows):
    resistance, _, motional, f0, q = model
    excursion = loss = peak = 0.
    for f, v, i, *_ in rows:
        zm = motional / complex(1, q*(f/f0-f0/f))
        excursion += abs(zm)*i / (math.tau*f)
        loss += resistance*i*i/2
        peak += v
    return Bounds(excursion, loss, peak)


@dataclass(frozen=True)
class Identification:
    model: tuple
    residual: float
    reference: Bounds


def identify(rows):
    samples = observations(rows)
    train = [row for n, row in enumerate(samples) if n % 4 != 2]
    test = samples[2::4]
    model = fit(train)
    residual = error(model, test)
    if max(error(model, train), residual) > .05:
        raise ValueError("poor small-signal fit")
    return Identification(model, residual, bounds(model, rows))


class BurstReplay:
    """Non-replenishing I²R budget. No cooling credit without a thermal model."""
    def __init__(self, reference):
        self.reference = reference
        self.remaining = .32 * reference.reference.loss_proxy
        self.failed = False

    def step(self, rows, dt):
        if self.failed:
            return 0.
        try:
            if not 0 < dt <= .32 or not math.isfinite(dt):
                raise ValueError("invalid time")
            samples = observations(rows)
            if any(abs(response(self.reference.model, f)-z) > .1*abs(z)
                   for f, z in samples):
                raise ValueError("load change")
            x = bounds(self.reference.model, rows)
            ref = self.reference.reference
            gain = min(1., ref.excursion_proxy / x.excursion_proxy,
                       ref.peak_proxy / x.peak_proxy,
                       math.sqrt(ref.loss_proxy / x.loss_proxy),
                       math.sqrt(self.remaining / (dt*x.loss_proxy)))
            self.remaining = max(0., self.remaining - gain**2 * dt*x.loss_proxy)
            return gain
        except (TypeError, ValueError, IndexError, ArithmeticError):
            self.failed = True
            return 0.


if __name__ == "__main__":
    data = json.loads(Path(__file__).with_name('counts.json').read_text())
    for side in 'LR':
        rows = data[side]
        ref = identify(rows)
        print(side, 'f0=%.1f Hz Q=%.3f held-out NRMSE=%.3f%%' %
              (*ref.model[3:], 100*ref.residual))
        print('Reference', ref.reference)
        print('Simulation only, 320 ms followed by another 320 ms',
              end=' ')
        replay = BurstReplay(ref)
        print(replay.step(rows, .32), replay.step(rows, .32))
