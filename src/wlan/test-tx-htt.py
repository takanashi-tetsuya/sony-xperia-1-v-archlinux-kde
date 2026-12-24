from pathlib import Path
from runpy import run_path
import warnings

review = run_path(str(Path(__file__).with_name('tx-htt.py')))['review']


def sample(i, n, valid=1, resets=0):
    return f"""tx-phase 0 {i}.0 httreq {i} 1
tx-phase 0 {i}.1 htttx {i} 0 {n} {n} 0 0 0 0 {resets} 0 0 0 {valid} {n} {n} 0
tx-phase 0 {i}.2 httdone {i}
"""


a, b = sample(1, 2), sample(2, 4)
assert list(review(a + b, '-1')) == []
rows = list(review(b + a))
assert rows[0] == (1, 1, {}) and rows[1][2]['total_ota'] == rows[1][2]['coex_abort'] == 2
assert 'coex_abort' not in list(review(a + sample(2, 4, valid=0)))[1][2]
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter('always')
    rows = list(review(a + sample(2, 4, valid=170)))
    assert len(caught) == 1 and 'Non-boolean coex' in str(caught[0].message)
    assert 'coex_abort' not in rows[1][2] and rows[1][2]['queued'] == 2
for gap in (sample(3, 5), sample(2, 1), sample(2, 5, resets=1)):
    assert not list(review(a + gap))[1][2]
assert list(review('tx-phase 0 1.0 httfail 1 -12')) == [(1, 'send-failed', {})]
assert list(review('tx-phase 0 1.0 httreq 1 1')) == [(1, 'incomplete', {})]
for bad in (a + a, a.replace('1.2', '0.2'), sample(1, 2**32), a.replace('htttx 1', 'htttx')):
    try:
        list(review(bad))
    except ValueError:
        continue
    raise AssertionError('bad HTT sample accepted')
