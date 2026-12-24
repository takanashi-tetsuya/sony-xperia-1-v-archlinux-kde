"""Run the exact launch decision with two inert stand-ins under a temp dir."""
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile

source = Path(__file__).with_name('start').read_text()
with tempfile.TemporaryDirectory() as name:
    tmp = Path(name)
    official = tmp / 'official'
    experimental = tmp / 'NetworkManager'
    for path in (official, experimental):
        path.write_text('#!/bin/sh\necho ' + path.name + ' "$@"\n')
        path.chmod(0o755)
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    marker = tmp / 'policy'
    manifest = tmp / 'daemon.sha256'
    manifest.write_text(digest(experimental) + '  NetworkManager\n')
    script = tmp / 'start'
    script.write_text(re.sub(r'expected=[0-9a-f]{64}', 'expected=' + digest(official), source)
                      .replace('/usr/bin/NetworkManager', str(official))
                      .replace('/run/NetworkManager/conf.d/80-xperia-wlan.conf', str(marker))
                      .replace('/run/pdx234-nm-attempt', str(tmp / 'once')))
    def check(expected):
        output = subprocess.check_output(['bash', str(script)], text=True, stderr=subprocess.PIPE)
        assert output.splitlines()[-1] == expected.name + ' --no-daemon'
    check(official)
    marker.write_text('wifi.wake-on-wlan=4\n')
    check(official)
    marker.write_text('wifi.wake-on-wlan=0\n')
    stock = official.read_bytes()
    official.write_bytes(stock + b'\n')
    check(official)
    official.write_bytes(stock)
    candidate = experimental.read_bytes()
    experimental.write_bytes(candidate + b'\n')
    check(official)
    experimental.write_bytes(candidate)
    check(experimental)
    check(official)
print('NM absent policy, stock change, digest mismatch, first start and fallback OK')
