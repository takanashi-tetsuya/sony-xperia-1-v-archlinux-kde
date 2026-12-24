"""Simulated stock partitions only. No device access or real mount commands."""
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

recipe = Path(__file__).resolve().parents[2] / 'packages/pdx234-hexagonrpc'
functions = runpy.run_path(str(recipe / 'stock-sensors'))
scope = functions['main'].__globals__


def simulate(cmd, **kwargs):
    if cmd[0] == 'mount':
        path = Path(cmd[-1])
        if path.name == 'vendor':
            config = path / 'etc/sensors/config'
            config.mkdir(parents=True)
            (config / 'fake.json').write_text('{}')
            (config.parent / 'sns_reg_config').write_text('fixture')
        elif path.name == 'persist':
            for name in ('registry', 'factory_data'):
                target = path / 'sensors/registry' / name
                target.mkdir(parents=True)
                (target / 'dummy').write_text('fixture')
        else:
            raise AssertionError(cmd)
    elif cmd[0] not in ('umount', 'dmsetup'):
        raise AssertionError(cmd)
    return subprocess.CompletedProcess(cmd, 0)


class Sensors(unittest.TestCase):
    def test_registry(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / 'staged'
            with patch.dict(scope, TAIL=temp, linear_table=lambda _, name, slot:
                            'fake' if name == 'vendor_a' else None), \
                    patch.object(subprocess, 'run', side_effect=simulate) as calls:
                self.assertFalse(scope['stage'](str(out), '_b'))
                self.assertTrue(scope['stage'](str(out), '_a'))
            self.assertEqual((out/'sensors/sns_reg.conf').read_text(),'fixture')
            self.assertTrue((out/'sensors/config/fake.json').is_file())
            self.assertTrue((out/'sensors/registry/dummy').is_file())
            self.assertTrue((out/'sensors/registry/factory_data/dummy').is_file())
            dm = [c.args[0] for c in calls.call_args_list if c.args[0][0] == 'dmsetup']
            self.assertEqual(dm[0][:3], ['dmsetup', 'create', '--readonly'])
            self.assertEqual(dm[1], ['dmsetup', 'remove', dm[0][-1]])

    def test_reject_other_directory(self):
        with patch.object(sys, 'argv', ['stock-sensors','--dsp','adsp','/tmp/fake']), \
                patch.dict(scope, stage=unittest.mock.Mock()) as methods:
            with self.assertRaises(SystemExit):
                methods['main']()
            methods['stage'].assert_not_called()


if __name__ == '__main__':
    unittest.main()
