"""Offline unit tests for the hostless downlink. No live audio devices."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'voice'))
import callvolume as cv


def record(value, port='[Out] Earpiece', index=42):
    return dict(index=index, name='alsa_output.platform-sound.Voice_Call__Earpiece__sink',
                active_port=port, mute=False, volume={k:{'value':value} for k in ('left','right')})


class Volume(unittest.TestCase):
    def test_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'state'/'levels.json'
            self.assertEqual(cv.load(path), cv.DEFAULTS)
            levels = {'receiver':1, 'speaker':6}
            cv.save(path, levels)
            self.assertEqual(cv.load(path), levels)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            for text in ['{', '{}', '{"receiver":2,"speaker":8}', '{"receiver":true,"speaker":6}']:
                path.write_text(text)
                self.assertEqual(cv.load(path), cv.DEFAULTS)

    def test_bands(self):
        self.assertIsNone(cv.step(0))
        self.assertEqual(cv.step(1), 0)
        self.assertEqual(cv.step(cv.UNITY), 7)
        self.assertEqual(cv.step(2*cv.UNITY), 7)
        for i in range(8):
            self.assertEqual(cv.step((2*i+1)*cv.UNITY//16), i)

    def test_filter(self):
        valid = record(30000)
        wrong = [record(100, '[Out] Speaker'), dict(valid, name='bluez_output.earpiece'),
                 dict(valid, active_port=None)]
        self.assertIsNone(cv.sink(wrong))
        self.assertIsNone(cv.sink([valid,valid]))
        self.assertEqual(cv.sink(wrong+[valid]), (42, 30000, False))
        self.assertEqual(cv.sink([record(100,{'name':'[Out] Earpiece'})]), (42,100,False))

    def test_restore_and_change(self):
        a = Mock(state='active',volume=2,silent=False)
        b = cv.Bridge(a)
        b.process = Mock()
        row = record(65536)
        writes = []
        def pulse(*args):
            if args[0]=='-f':
                return json.dumps([row])
            writes.append(args)
        with patch.object(cv,'pactl',pulse):
            b.sync()
            self.assertEqual(writes,[('set-sink-volume','42','20480'),('set-sink-mute','42','0')])
            a.output_change.assert_not_called()
            row.update(record(20480))
            b.refresh()
            a.output_change.assert_not_called()
            row.update(record(52000))
            b.refresh()
            a.output_change.assert_called_once_with(6,False)
            a.output_change.reset_mock()
            row['mute']=True
            b.refresh()
            a.output_change.assert_called_once_with(2,True)
            a.output_change.reset_mock()
            row.update(record(65536,index=44))
            b.refresh()
            self.assertEqual(writes[-1], ('set-sink-mute','44','0'))
            a.output_change.assert_not_called()
            a.state='idle'
            row.update(record(65536,index=45))
            b.refresh()
            self.assertEqual(len(writes),4)


if __name__=='__main__':
    unittest.main()
