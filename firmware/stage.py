"""Reproduce the subset of clean166 firmware that can be checked locally.

The board container layout follows local/firmware.py, takanashi-tetsuya/
denial-pdx234 (274f101a186b071956cc31b5f142b3dce678ef8c). No audio deployment.
"""
from pathlib import Path
import hashlib
import os
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WLAN = 'ath12k/WCN7850/hw2.0'
BOARD = (b'bus=pci,vendor=17cb,device=1107,subsystem-vendor=17cb,'
         b'subsystem-device=1107,qmi-chip-id=2,qmi-board-id=49')


def entry(kind, data):
    return struct.pack('<II', kind, len(data)) + data + bytes(-len(data) % 4)


def board_file(bdf, regdb):
    name = entry(0, BOARD)
    return (b'QCA-ATH12K-BOARD'.ljust(20, b'\0')
            + entry(0, name + entry(1, bdf))
            + entry(1, name + entry(1, regdb)))


def main():
    os.umask(0o077)
    vendor = ROOT/'build/local-stock/vendor'
    dest = ROOT/'build/firmware-review'
    if os.path.lexists(dest):
        raise SystemExit('Refusing to replace build/firmware-review')
    if not vendor.is_dir():
        raise SystemExit('Run firmware/local.py with --save first')
    by_hash = {}
    for line in (HERE/'vendor.sha256').read_text().splitlines():
        digest, name = line.split()
        data = (vendor/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit('Mismatched input ' + name)
        by_hash[digest] = data
    generated = {
        WLAN + '/board-2.bin': board_file((vendor/'etc/wifi/bdwlan.e31').read_bytes(),
                                         (vendor/'etc/wifi/regdb.bin').read_bytes()),
        WLAN + '/qdss.cfg': subprocess.check_output(
            [sys.executable, '-IB', ROOT/'packages/pdx234-wcn/qdss.py']),
    }
    held = []
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        out = Path(tmp)/'review'
        for line in (HERE/'boot-files.sha256').read_text().splitlines():
            digest, name = line.split()
            name = name.removeprefix('./')
            data = generated.get(name, by_hash.get(digest))
            if data is None or name.startswith('cirrus/'):
                held.append(name)
                continue
            if hashlib.sha256(data).hexdigest() != digest:
                raise SystemExit('Mismatched output ' + name)
            target = out/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        if len(held) != 6 or sum(p.is_file() for p in out.rglob('*')) != 11:
            raise SystemExit('Review inventory mismatch')
        out.rename(dest)
    print('Verified firmware for review only. Omitted:', *held, sep='\n')


if __name__ == '__main__':
    main()
