"""Small-signal series resistance, inductance and motional resonance in VMON/IMON counts."""
import math


def response(model, f):
    r, l, m, f0, q = model
    return r + 1j*l*f/1000 + m/(1 + 1j*q*(f/f0 - f0/f))


def fit(rows):
    if len(rows) < 10 or len(set(f for f, z in rows)) != len(rows):
        raise ValueError('inadequate spectral coverage')
    if not all(math.isfinite(f) and f > 0 and math.isfinite(abs(z)) and abs(z) > 0
               for f, z in rows):
        raise ValueError('invalid observation')
    count = len(rows)
    x = [f/1000 for f, _ in rows]
    xx = sum(t*t for t in x)
    r0 = sum(z.real for f, z in rows)/count
    l0 = sum(z.imag*t for t, (_, z) in zip(x, rows))/xx
    y = [z-r0-1j*t*l0 for t, (_, z) in zip(x, rows)]

    def candidate(f0, q):
        h = [1/(1+1j*q*(f/f0-f0/f)) for f, _ in rows]
        # Project out series terms before fitting peak height.
        rh = sum(t.real for t in h)/count
        lh = sum(t.imag*s for t, s in zip(h, x))/xx
        d = [t-rh-1j*s*lh for t, s in zip(h, x)]
        m = sum((v*t.conjugate()).real for v, t in zip(y, d))/sum(abs(t)**2 for t in d)
        model = (r0-m*rh, l0-m*lh, m, f0, q)
        return sum(abs(v-m*t)**2 for v, t in zip(y, d)), model

    lo, hi = min(f for f, _ in rows), max(f for f, _ in rows)
    _, best = min(candidate(f, q) for f, _ in rows for q in (.25,.5,1,2,4,8,16,32))
    for j in range(10):
        _, _, _, center, peak_q = best
        _, best = min(candidate(center * 2**(i/2**(j+4)), peak_q * 2**(k/2**(j+2)))
                      for i in range(-3,4) for k in range(-3,4))
    if not (all(v > 0 for v in best) and lo < best[3] < hi):
        raise ValueError('no in-band passive fit')
    return best


def error(model, rows):
    return math.sqrt(sum(abs(response(model, f)-z)**2 for f,z in rows) /
                     sum(abs(z)**2 for _,z in rows))
