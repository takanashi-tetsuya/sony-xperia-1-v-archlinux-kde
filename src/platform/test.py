"""Exercise policy without device access, system clock changes or partition writes."""
import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch


def module(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + '.py'))
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


slot = module('slot')
clock = module('clock')


class Platform(unittest.TestCase):
    def test_status(self):
        self.assertEqual(slot.classify({54}, slot.bits('GUID:48,49,50,51,53,54'), {'b'}), (True, 5))
        self.assertEqual(slot.classify({54}, {50, 51, 52}, set()), (False, 3))

    def test_ambiguous_or_wrong_slot(self):
        for a, b, suffix in [({50}, {50}, set()), (set(), {50}, {'a'}),
                             (set(), {50, 55}, set()), (set(), set(), set())]:
            with self.assertRaises(RuntimeError):
                slot.classify(a, b, suffix)

    def test_already_successful(self):
        mark = Mock()
        self.assertEqual(slot.confirm(lambda: (True, 0), lambda: False, mark), 'already-successful')
        mark.assert_not_called()

    def test_unhealthy_or_changed(self):
        for healthy in [False, True]:
            mark = Mock()
            with self.assertRaises(RuntimeError):
                slot.confirm(Mock(side_effect=[(False, 3), (False, 2)]), lambda: healthy, mark)
            mark.assert_not_called()

    def test_readback_required(self):
        for success in (True, False):
            mark = Mock()
            read = Mock(side_effect=[(False, 3), (False, 3), (success, 0)])
            if success:
                self.assertEqual(slot.confirm(read, lambda: True, mark), 'confirmed')
            else:
                with self.assertRaises(RuntimeError):
                    slot.confirm(read, lambda: True, mark)
            mark.assert_called_once_with()

    def test_offline_clock(self):
        now = 1790000000
        self.assertEqual(clock.estimate(now, 120, [now, 60]), now + 60)
        for sample in ([now, 121], [now - 240, 60], [now + 40000000, 0], [0, 0]):
            self.assertIsNone(clock.estimate(now, 120, sample))

    def test_network_anchor(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.multiple(clock, STATE=root, ANCHOR=root/'anchor', SYNCED=root/'sync'):
                self.assertEqual(clock.save(1790000000, 41), 'awaiting-sync')
                self.assertFalse(clock.ANCHOR.exists())
                clock.SYNCED.touch()
                self.assertEqual(clock.save(1790000000, 41), 'saved')
                self.assertEqual(clock.restore(1790000000, 71), 'already-synchronized')
                clock.SYNCED.unlink()
                with patch.object(clock.time, 'time', return_value=1790000000), \
                        patch.object(clock.time, 'clock_settime') as update:
                    self.assertEqual(clock.restore(1790000000, 71), 'restored')
                    update.assert_called_once_with(clock.time.CLOCK_REALTIME, 1790000030)


if __name__ == '__main__':
    unittest.main()
