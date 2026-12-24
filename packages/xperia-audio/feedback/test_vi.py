import json
import struct
import unittest
from pathlib import Path
from analysis import identify
from vi.spectrum import burst, synchronized, WINDOW, BINS


class Monitor(unittest.TestCase):
    def test_measurement(self):
        record = json.loads(Path(__file__).with_name("baseline.json").read_text())
        metrics = identify(record)
        self.assertEqual(metrics['L']['target_over_other_db'], 41.60)
        self.assertEqual(metrics['R']['target_over_other_db'], 40.17)
        record['burst'].reverse()
        with self.assertRaises(ValueError):
            identify(record)

    def test_transfer(self):
        for side in (1, 2):
            pairs = list(struct.iter_unpack('<hh', b''.join(burst(side))))
            self.assertEqual(len(pairs), 15360)
            self.assertTrue(all(row[2-side] == 0 for row in pairs))
            x = [row[side-1] for row in pairs]
            self.assertEqual(max(map(abs, x)), 512)
            signal = b''.join(struct.pack('<ii', 64*v, 16*v) for v in x)
            # Neither onset nor period boundaries are locked to the recorder.
            data = bytes((4*WINDOW+147)*8) + signal + bytes((10*WINDOW-147)*8)
            results = synchronized(data)
            self.assertEqual([r[0] for r in results], list(BINS))
            for r in results:
                self.assertEqual(r[3:], [4., 0., 1.])

    def test_invalid(self):
        for buf in (b'abc', bytes(80), bytes(WINDOW*8*20),
                    struct.pack('<ii', 0x7fffff, 1)*WINDOW*12):
            with self.assertRaises(ValueError):
                synchronized(buf)

from vi.fit import fit, response
from vi.shadow import identify as identify_load, BurstReplay


class Model(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).parent/'vi/counts.json').read_text())

    def test_known_network(self):
        known = (1., .04, .37, 975., 2.5)
        estimated = fit([(f, response(known, f)) for f in BINS])
        for actual, expected in zip(estimated, known):
            self.assertLess(abs(actual/expected-1), .002)

    def test_held_out(self):
        for side, center in [('L', 1100), ('R', 819)]:
            rows = self.data[side]
            model = identify_load(rows)
            self.assertLess(model.residual, .02)
            self.assertAlmostEqual(model.model[3], center, delta=1.)
            probe = BurstReplay(model)
            self.assertEqual(probe.step(rows, .32), 1)
            self.assertEqual(probe.step(rows, .32), 0)
            louder = [[f, 2*v, 2*i, *z] for f, v, i, *z in rows]
            self.assertAlmostEqual(BurstReplay(model).step(louder, .16), .5)

    def test_bad_feedback_latches(self):
        good = self.data['L']
        reference = identify_load(good)
        for index, bad in [(0, 200), (1, float('inf')), (1, 8388607), (2, 0),
                           (3, -1), (4, 100), (5, .7)]:
            changed = [r.copy() for r in good]
            changed[1][index] = bad
            replay = BurstReplay(reference)
            self.assertEqual(replay.step(changed, .04), 0)
            self.assertEqual(replay.step(good, .04), 0)
        for invalid in ([], good[1:], self.data['R'], None):
            self.assertEqual(BurstReplay(reference).step(invalid, .04), 0)
        for seconds in (0, -.1, .5, float('nan')):
            self.assertEqual(BurstReplay(reference).step(good, seconds), 0)

    def test_same_impedance_different_excursion(self):
        # Reflected mechanical impedance is (Bl)^2 / (Rms + j(w M - K/w)).
        # Scaling both Bl and the mechanical terms preserves the electrical
        # measurement but changes displacement for identical coil current.
        import math
        for f in BINS:
            w = math.tau*f
            mechanical = 0.4 + 1j*(w*.0001 - 2100/w)
            electrical_a = 1.2**2 / mechanical
            electrical_b = 2.4**2 / (4*mechanical)
            self.assertAlmostEqual(abs(electrical_a - electrical_b), 0.)
            displacement_a = abs(electrical_a)/(w*1.2)
            displacement_b = abs(electrical_b)/(w*2.4)
            self.assertAlmostEqual(displacement_a / displacement_b, 2.)
