"""Exercise the trial against fake sysfs, never the host PCI tree."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('parallel', Path(__file__).with_name('parallel.py'))
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
with TemporaryDirectory() as root:
    root = Path(root)
    p.endpoint = root / '1c00000.pcie' / p.bdf
    p.driver = root / 'driver'
    p.state = root / 'test'
    p.compatible = root / 'compatible'
    p.compatible.write_bytes(b'sony,pdx234\0qcom,sm8550\0')
    p.driver.mkdir()
    (p.driver / 'bind').touch()
    (p.driver / 'unbind').touch()
    iface = p.endpoint / 'net/wlan0'
    (iface / 'phy80211').mkdir(parents=True)
    (p.endpoint / 'power').mkdir()
    (p.endpoint / 'vendor').write_text('0x17cb')
    (p.endpoint / 'device').write_text('0x1107')
    (p.endpoint / 'power/wakeup').write_text('disabled')
    (iface / 'flags').write_text('0x1002')
    link = p.endpoint / 'driver'
    link.symlink_to(p.driver)
    (iface / 'carrier').write_text('0')
    responses = {'systemctl': 'active', 'busctl': 'u 10', 'info': 'type managed',
                 'link': 'Not connected.'}
    p.command = lambda cmd, *args: responses[args[-1] if cmd == 'iw' else cmd]
    for item, invalid, reason in [('info', 'type AP', 6), ('link', 'Connected', 7),
                                  ('link', '', 7), ('busctl', 'u 70', 4)]:
        with patch.dict(responses, {item: invalid}):
            assert p.eligible() == reason
    (iface / 'flags').write_text('0x1003')
    assert p.eligible() == 0
    p.detach()
    for path, bad, reason in ((p.endpoint/'vendor','0x0000',1),
                              (p.endpoint/'power/wakeup','enabled',2),
                              (iface/'carrier','1',8)):
        original = path.read_text()
        path.write_text(bad)
        p.arm()
        p.detach()
        assert p.report(0)['skip'] == reason
        path.write_text(original)
    p.arm()
    (p.state/'request').write_text('0')
    p.detach()
    assert not (p.state/'pending').exists() and not (p.driver/'unbind').read_text()
    write = Path.write_text

    def simulate(path, content):
        if path == p.driver/'unbind':
            assert content == p.bdf and (p.state/'pending').exists()
            link.unlink()
        if path == p.driver/'bind':
            assert content == p.bdf and not link.exists()
            link.symlink_to(p.driver)
        return write(path, content)

    with patch.object(Path, 'write_text', simulate):
        p.arm()
        p.detach()
        assert not link.exists()
        try:
            p.arm()
            raise AssertionError('overlapping trial')
        except RuntimeError:
            pass
        link.symlink_to(root)
        try:
            p.restore()
            raise AssertionError('foreign driver')
        except RuntimeError:
            pass
        link.unlink()
        p.restore()
        p.restore()
        summary = p.report(0)
        assert not summary['pending'] and p.bound()
        assert all(event in summary for event in p.events)
print('WCN7850 disabled, guard, expiry, overlap and recovery cases OK')
