from pathlib import Path
from runpy import run_path

module = run_path(str(Path(__file__).with_name('tx-radio.py')))
analyze = module['analyze']
assert module['s32'](4294967266) == -30
assert module['s32'](0) == 0
report = """tx-phase -1 0.000100 context 0 1 0 0 1 0 1
tx-phase 0 0.500100 dwell 2437 -96 5000 1000 0 100
tx-phase 0 1.000100 context 0 1 0 0 1 0 1
tx-phase 0 1.501100 result 0 1 1 1 0 1 0
tx-phase 0 1.501120 radio 0 1 4294967295 0
tx-phase 0 1.510100 context 0 1 0 0 1 0 1
tx-phase 0 1.514100 result 0 0 1 0 0 1 0
tx-phase 0 1.514100 radio 0 0 420 45"""
radio, dwell = analyze([report, '\n'.join(reversed(report.splitlines()))])
assert radio == [(1.0001, 'auth', 501, 1, 4294967295, 0), (1.5101, 'assoc', 4, 0, 420, 45)]
assert dwell == {2437: [(500100, 20.0, -96, 0, 100)]}
legacy = """1.501130 completion 0 1 0
join 0 1.514120 assoc-complete 0 0 1
join -1 1.514120 assoc-complete 0 1 0
1.515000 completion 0 0 1
join 0 1.516000 assoc-complete 0 0 1"""
assert module['coverage']([report, legacy, legacy]) == (
    4, [(1515000, 'auth', 0, 0), (1516000, 'assoc', 0, 0)], [])
assert module['coverage']([report, '1.514105 completion 0 0 1'])[1] == [(1514105, 'auth', 0, 0)]
for invalid in (report.replace('420', '0'), report.replace('5000', '0'),
                report.replace('420', '4294967296'), report.replace('420 45', '420'),
                report.replace('2437', '5000'),
                report.replace('5000', '999'), report.replace('1.501120', '1.512120'),
                report.replace('radio 0 1', 'radio 0 0'), report.rsplit('\n', 1)[0]):
    try:
        analyze([invalid])
    except ValueError:
        continue
    raise AssertionError('accepted inconsistent radio events')
events = """1.000000 phase wmi-end
1.250000 submit 0 128 0 30 60 3 1
1.750000 completion 0 1 0
1.760000 submit 0 128 0 30 60 3 1
1.780000 completion 0 0 1"""
assert module['scan_gaps']([events, events]) == {1: [250]}
assert not module['scan_gaps']([events.replace('128', '64')])
assert not module['scan_gaps']([events.replace('1.250000', '1.200000 scan-start 95\n1.250000')])
print('WMI radio pairing, boot separation, duplicate snapshots and CCA checks OK')
