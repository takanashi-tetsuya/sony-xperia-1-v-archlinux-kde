"""Compare short, single-queue HTT intervals across independent boot traces.

Only correlate with one observed authentication completion. Firmware counters
are radio-wide. A correlation cannot establish what a particular peer received.
"""
import argparse
from collections import Counter
from pathlib import Path
from runpy import run_path

compare = run_path(str(Path(__file__).with_name('tx-path.py')))['compare']
review = run_path(str(Path(__file__).with_name('tx-htt.py')))['review']


def windows(text, boot):
    lines = [p for line in text.splitlines() if len(p := line.split()) >= 5 and p[:2] == ['tx-phase', boot]]
    extended = any(p[3] == 'httpath' for p in lines)
    times = {}
    results = []
    for p in lines:
        stamp, kind = float(p[2]), p[3]
        if kind in ('httreq', 'htttx', 'httdone'):
            times[int(p[4]), kind] = stamp
        elif kind == 'result':
            if len(p) != 11:
                raise ValueError('invalid result')
            results.append((stamp, int(p[5]), int(p[7])))

    if extended:
        pairs = ((i, status, delta) for i, status, _, delta in compare(text, boot))
    else:
        pairs = review(text, boot)
    for i, status, delta in pairs:
        if delta.get('queued') != 1 or delta.get('reaped') != 1:
            continue
        start = times[i-1, 'htttx']
        req = times[i, 'httreq']
        end = times[i, 'httdone']
        if not 0 < end - start <= 1.0:
            continue
        matches = [r for r in results if start < r[0] <= end]
        if len(matches) != 1:
            continue
        stamp, result, auth = matches[0]
        if auth == 1 and result == status and 0 <= req - stamp <= 0.010:
            yield i, status, delta


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--boot', choices=['0', '-1'], default='0')
    args = parser.parse_args()
    counts = Counter()
    for i, status, delta in windows(args.report.read_text(), args.boot):
        label = 'extended' if 'seq_posted' in delta else 'basic'
        counts[status, label, delta['total_ota']] += 1
        print(i, status, label, {k: v for k, v in delta.items() if v})
    print('status coverage raw_ota_delta intervals')
    for key, count in sorted(counts.items()):
        print(*key, count)
