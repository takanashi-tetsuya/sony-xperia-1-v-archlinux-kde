import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
import unittest
import struct

sys.path.insert(0, str(Path(__file__).parent))
import radio


class Radio(unittest.TestCase):
    def test_vectors(self):
        # Fixed synthetic SoC number, for the public regression test.
        for kind, expected in [('wifi','76:83:68:7b:ca:02'), ('bluetooth','e2:06:37:2e:5c:f4')]:
            self.assertEqual(radio.identity(kind, b'31415926').hex(':'), expected)
        for kind in ('wifi','bluetooth'):
            self.assertNotEqual(radio.identity(kind,b'1'), radio.identity(kind,b'2'))

    def test_dt(self):
        with TemporaryDirectory() as root:
            path = Path(root)
            (path/'compatible').write_bytes(b'other')
            self.assertFalse(radio.needs_wifi(path))
            (path/'compatible').write_bytes(b'pci17cb,1107\0')
            self.assertTrue(radio.needs_wifi(path))
            for prop in ('mac-address', 'local-mac-address'):
                (path/prop).touch()
                self.assertFalse(radio.needs_wifi(path))
                (path/prop).unlink()

    def test_controller(self):
        present = struct.pack('<HH',1,0)
        empty = bytes(2)
        for flags, result in [(0,'no-address-request'),(1,'no-address-request'),(2,'fallback')]:
            q = Mock(side_effect=[empty,present,struct.pack('<HII',0,2,flags),b''])
            with patch.object(radio,'serial',return_value=b'31415926'):
                self.assertEqual(radio.provision(q,0),result)
            if flags == 2:
                q.assert_called_with(radio.SET_ADDRESS,0,bytes.fromhex('e2:06:37:2e:5c:f4'.replace(':',''))[::-1])
            else:
                self.assertEqual(q.call_count,3)
        q = Mock(return_value=present)
        self.assertEqual(radio.provision(q,0),'configured')
        q.assert_called_once_with(radio.LIST)

    def test_command(self):
        sock = Mock()
        message = struct.pack('<HHHHB',1,0,3,radio.CONFIG,0)
        sock.recv.side_effect = [message, struct.pack('<HHHHB',1,0,3,radio.SET_ADDRESS,0)]
        self.assertEqual(radio.request(sock,radio.SET_ADDRESS,0,bytes(6)),b'')
        sock.recv.side_effect = [message[:-1]+b'\x01']
        with self.assertRaises(RuntimeError):
            radio.request(sock,radio.CONFIG,0)
        with self.assertRaises(struct.error):
            radio.indices(b'\x01\x00')


if __name__ == '__main__':
    unittest.main()
