"""Offline pairing checks with reused WMI descriptor numbers."""
import runpy
from pathlib import Path

summarize = runpy.run_path(str(Path(__file__).with_name('analyze-auth.py')))['summarize']
events = [
    '0.01 scan-start 36',
    '0.02 priority 2',
    '0.03 phase wmi-start',
    '0.09 scan-end 0',
    '0.10 submit 0 128 0 23 46 3 1',
    '0.60 completion 0 1 0',
    '1.20 submit 0 128 0 23 46 3 1',
    '1.21 completion 0 0 1',
    '1.22 receive 11 0 0',
]
for sequence in (events, reversed(events)):
    counts, status, delays = summarize('driver-journal 0\n'+'\n'.join(sequence))
    assert counts['ack'] == counts['receive'] == 1
    assert counts['pending'] == 0 and 'unpaired' not in counts
    assert status == {1: 1, 0: 1} and delays == [500, 10]
counts, _, delays = summarize('\n'.join(events[-4:-2]))
assert counts['unpaired'] == counts['pending'] == 1 and not delays
print('Paired auth status, reverse journal and truncated logs OK')
