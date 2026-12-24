import struct
import unittest
import probe


class Frames(unittest.TestCase):
    def test_burst(self):
        burst = b"".join(probe.pulse())
        self.assertEqual(len(burst), 15360*4)
        values = [x for x, in struct.iter_unpack("<h", burst)]
        self.assertEqual(max(map(abs, values)), 512)
        data = b"".join(struct.pack("<I", (v << 8) & 0xffffff) for v in values)
        # Exclude the two tapered edge periods from the isolation check.
        left, right = probe.metrics(data[1920*8:-1920*8])
        self.assertEqual(left[0], 131072)
        self.assertEqual(right[0], 131072)
        self.assertGreater(left[2], 130000)
        self.assertGreater(right[3], 130000)
        self.assertLess(left[3], 100)
        self.assertLess(right[2], 100)

    def test_quiet(self):
        self.assertEqual(probe.metrics(bytes(1920*8)), [(0,0,0,0)]*2)
        for bad in (b"", bytes(1920*8-1), bytes(1920*8+1)):
            with self.assertRaises(ValueError):
                probe.metrics(bad)
