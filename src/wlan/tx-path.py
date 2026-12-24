"""Compare adjacent TX PDEV replies. Missing TLVs are not zero counters."""
import argparse
from pathlib import Path
import runpy

review = runpy.run_path(str(Path(__file__).with_name('tx-htt.py')))['review']
PATH = ('hw_filter xretry drop_xretry illegal_rate phy_underrun txop_overflow '
        'seq_posted seq_failed seq_completed seq_restarted seq_paused '
        'sw_flush hw_filtered truncated ack_tlv').split()
STOP = ['thermal', 'dfs', 'abort_suspend']


def compare(text, boot='0'):
    samples = list(review(text, boot))
    data = {}
    for line in text.splitlines():
        p = line.split()
        if len(p) < 5 or p[:2] != ['tx-phase', boot]:
            continue
        kind = p[3]
        if kind not in ('httpath', 'httstop', 'httflush', 'httreq', 'httdone'):
            continue
        i, *v = map(int, p[4:])
        if not 1 <= i <= 20 or (i, kind) in data:
            raise ValueError('duplicate or invalid sample')
        if kind in ('httpath', 'httstop', 'httflush'):
            if len(v) != (16 if kind == 'httpath' else 4) or min(v) < 0:
                raise ValueError('invalid path counters')
            if kind == 'httflush':
                n, total, first, value = v
                if not (0 < n <= 150 and first <= n and value <= total <= n * (2**32-1)
                        and (first == n) == (total == 0) == (value == 0)):
                    raise ValueError('invalid flush histogram')
            elif max(v) >= 2**32:
                raise ValueError('overflow')
        data[i, kind] = float(p[2]), v

    def get(i, k):
        if (i, k) not in data:
            return None
        stamp, values = data[i, k]
        if not data[i, 'httreq'][0] <= stamp <= data[i, 'httdone'][0]:
            raise ValueError('out of order')
        return values

    for i, status, delta in samples:
        if not delta:
            continue
        before, after = get(i-1, 'httpath'), get(i, 'httpath')
        if not before or not after or before[0] != after[0] or after[0] < 168:
            continue
        changes = {k: b-a for k, a, b in zip(PATH, before[1:], after[1:], strict=True)}
        if min(changes.values()) < 0:
            continue
        old, new = get(i-1, 'httstop'), get(i, 'httstop')
        if old and new and after[0] >= 280:
            for k, a, b in zip(STOP, old[:3], new[:3], strict=True):
                if b >= a:
                    changes[k] = b-a
        old, new = get(i-1, 'httflush'), get(i, 'httflush')
        if old and new and old[0] == new[0] and new[1] >= old[1]:
            changes['flush_bins_total'] = new[1]-old[1]
        yield i, status, after[0], delta | changes


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--boot', choices=['0', '-1'], default='0')
    args = parser.parse_args()
    rows = list(compare(args.report.read_text(), args.boot))
    if not rows:
        parser.error('no comparable TX path observations')
    for i, status, size, changes in rows:
        print(i, status, size, {k: v for k, v in changes.items() if v})
