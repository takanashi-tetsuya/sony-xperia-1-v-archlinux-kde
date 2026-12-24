from pathlib import Path
from runpy import run_path

compare = run_path(str(Path(__file__).with_name('tx-path.py')))['compare']


def sample(i, n, length=280):
    path = ' '.join([str(n)]*15)
    return f"""tx-phase 0 {i}.0 httreq {i} 1
tx-phase 0 {i}.1 htttx {i} 0 {n} {n} 0 0 0 0 0 0 0 0 0 0 {n} 0
tx-phase 0 {i}.1 httpath {i} {length} {path}
tx-phase 0 {i}.1 httflush {i} 80 {n} 2 {n}
tx-phase 0 {i}.1 httstop {i} 1 1 {n} 0
tx-phase 0 {i}.2 httdone {i}
"""


a, b = sample(1, 1), sample(2, 3)
assert not list(compare(a+b, '-1'))
assert not list(compare(a+sample(2, 2, 168)))
assert not list(compare(b+sample(3, 1)))
assert not list(compare(a+sample(3, 5)))
d = list(compare(b+a))[0][-1]
assert d['hw_filter'] == d['flush_bins_total'] == d['abort_suspend'] == 2
assert 'thermal' not in list(compare(a.replace('httstop', 'omitted')+b))[0][-1]
for bad in [b.replace('2.1 httpath', '2.7 httpath'), b.replace('80 3 2 3', '80 3 82 3'),
            b.replace('280 ', '280 0 '), b+b]:
    try:
        list(compare(a+bad))
    except ValueError:
        continue
    raise AssertionError('bad sample accepted')
print('TX path counters, timing, missing TLVs and malformed data OK')

windows = run_path(str(Path(__file__).with_name('tx-window.py')))['windows']
result = 'tx-phase 0 1.999 result 0 1 1 1 0 1 0\n'
trace = a.replace('1.', '1.5') + result + sample(2, 2)
assert list(windows(trace, '0'))[0][:2] == (2, 1)
assert not list(windows(trace, '-1'))
assert not list(windows(a.replace('1.', '1.5') + result + b, '0'))  # Multiple queued frames.
assert not list(windows(trace + result, '0'))
assert not list(windows(trace.replace('1.999', '1.900'), '0'))
assert not list(windows(trace.replace('result 0 1 1 1', 'result 0 1 1 0'), '0'))
assert not list(windows(trace.replace('result 0 1', 'result 0 0'), '0'))
assert not list(windows(trace.replace('2.2 httdone', '2.9 httdone'), '0'))
print('Single-frame interval and boot boundaries OK')
