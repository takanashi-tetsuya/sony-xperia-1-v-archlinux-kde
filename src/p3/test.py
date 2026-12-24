"""Exercise the phone-specific SSC rules and the boot-time readiness guard."""
import os, re, subprocess as sp, tempfile
from pathlib import Path as P
src=P(__file__).resolve().parent
rule=(src/'81-xperia-ssc.rules').read_text()
rows=re.search(r'ACCEL_MOUNT_MATRIX\}="([^"]+)"',rule)[1].split(';')
matrix=[list(map(int,row.split(','))) for row in rows]
for raw,expected in [((0,-1,0),(0,1,0)), ((-1,0,0),(1,0,0)), ((1,0,0),(-1,0,0)), ((0,0,1),(0,0,1))]:
    assert tuple(sum(v*w for v,w in zip(row,raw,strict=True)) for row in matrix)==expected
assert 'ssc-accel ssc-proximity' in rule
assert 'cs40l25-haptics' in (src/'72-xperia-feedback.rules').read_text()
with tempfile.TemporaryDirectory() as d:
    root=P(d)
    guard=(src/'ready').read_text().replace('/sys/class/misc/fastrpc-adsp',str(root/'node'))
    for name,cmd in {'qrtr-lookup':'echo "$ROW"', 'sleep':': '}.items():
        f=root/name
        f.write_text('#!/bin/sh\n'+cmd+'\n')
        f.chmod(0o700)
    def test(row):
        return sp.run(['bash','-c',guard],env=dict(PATH=d+':/usr/bin:/bin',ROW=row),capture_output=True).returncode==0
    assert not test('400 1 0 5 27')
    (root/'node').touch()
    assert not test('400 1 0 0 27')
    assert not test('401 1 0 5 27')
    assert test('400 1 0 5 24')
    assert test('400 1 0 5 27')
print('SSC axes, readiness and actuator match OK')
