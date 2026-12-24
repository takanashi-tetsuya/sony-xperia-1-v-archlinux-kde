"""Match one boot's redacted mac80211 events to its ath12k trace.

Pass the same report twice with 0, or the previous trace followed by
the next boot's report with -1. The latter also works for dev122, which
only instrumented authentication. Do not infer reception from TX status.
"""
import argparse
from collections import Counter
from pathlib import Path


def compare(trace, report, boot, *, partial=False):
    if boot not in ('-1', '0') or f'join-journal {boot} 0' not in report.splitlines():
        raise ValueError('no successful kernel history query')
    joined = sorted((float(fields[2]), fields[3:]) for row in report.splitlines()
                    if (fields := row.split())[:2] == ['join', boot])
    driver = sorted((float(fields[0]), fields[1:]) for row in trace.splitlines()
                    if row[:1].isdigit() and len(fields := row.split()) >= 3 and fields[1] in
                    ('submit', 'completion', 'scan-start', 'scan-end'))
    if not joined or not driver:
        raise ValueError('missing trace')
    if not any(data == ['target', 'first'] for _, data in joined):
        raise ValueError('missing association target')
    start = next((t for t, data in driver if data[0] == 'submit'), None)
    if start is None:
        raise ValueError('no authentication request')
    first_try = next((t for t, data in joined if data[0] == 'auth-try'), None)
    if first_try is None or abs(first_try-start) >= .1:
        raise ValueError('authentication clocks do not match')
    end = next((t for t, data in joined if t >= start and data == ['associated']), None)
    if end is None:
        raise ValueError('no successful association in retained history')
    counts = Counter()
    intervals = []
    pending_scan = None
    def incomplete(reason):
        if not partial:
            raise ValueError(reason)
        counts[('excluded', reason)] += 1

    for t, data in sorted(joined + driver):
        if not start <= t <= end:
            continue
        name = data[0]
        if name == 'scan-start':
            if pending_scan:
                incomplete('unpaired scan')
            pending_scan = (t, int(data[1]))
        elif name == 'scan-end':
            if not pending_scan:
                incomplete('missing start')
            elif data[1] != '0':
                incomplete('aborted scan')
            else:
                intervals.append((pending_scan[1], round(1000*(t-pending_scan[0]))))
            pending_scan = None
        elif name in ('completion', 'assoc-complete'):
            counts[(name, 'ack', int(data[3]))] += 1
        elif name in ('assoc-status', 'auth-timeout', 'assoc-timeout', 'local-abort', 'target'):
            counts[tuple(data)] += 1
    if pending_scan:
        incomplete('missing scan completion')
    return round((end-start)*1000), intervals, dict(counts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('boot', choices=['0', '-1'])
    parser.add_argument('--partial', action='store_true',
                        help='exclude incomplete and aborted scans and report their counts')
    args = parser.parse_args()
    total, scans, events = compare(args.trace.read_text(), args.report.read_text(), args.boot,
                                   partial=args.partial)
    print('First auth submission to associated (ms)', total)
    print('Complete scans (channels, ms)', scans, 'subtotal (ms)', sum(ms for _, ms in scans))
    print('Observed events', events)
