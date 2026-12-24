"""Summarize passive dev128 WMI observations from one boot of one device."""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median


ORDER = {'context': 0, 'result': 1, 'radio': 2, 'dwell': 3}
WIDTH = {'context': 7, 'result': 7, 'radio': 4, 'dwell': 6}


def s32(raw):
    """WMI passes ACK RSSI through a little-endian 32-bit field."""
    if not 0 <= raw < (1 << 32):
        raise ValueError('invalid unsigned 32-bit field')
    return raw if raw < 1 << 31 else raw - (1 << 32)


def coverage(reports):
    """Cross-check the two independently rate-limited current-boot log paths.

    A result is logged immediately before the legacy completion at the same
    call site. Match each once, without assuming descriptor IDs are unique.
    Use only after analyze() has paired the context/result/radio records.
    """
    detailed = set()
    completed = set()
    for report in reports:
        for line in report.splitlines():
            fields = line.split()
            if fields[:2] == ['tx-phase', '0'] and len(fields) == 11 and fields[3] == 'result':
                detailed.add((round(float(fields[2]) * 1e6), 'auth' if fields[7] == '1' else 'assoc',
                              int(fields[4]), int(fields[5])))
            elif fields[:2] == ['join', '0'] and len(fields) == 7 and fields[3] == 'assoc-complete':
                completed.add((round(float(fields[2]) * 1e6), 'assoc', int(fields[4]), int(fields[5])))
            elif len(fields) == 5 and fields[1] == 'completion':
                completed.add((round(float(fields[0]) * 1e6), 'auth', int(fields[2]), int(fields[3])))
    missing = []
    for event in sorted(completed):
        matches = [row for row in detailed if row[1:] == event[1:] and 0 <= event[0] - row[0] <= 10_000]
        if not matches:
            missing.append(event)
        else:
            detailed.remove(max(matches))
    return len(completed), missing, sorted(detailed)


def scan_gaps(reports):
    """Time the first 128-byte auth after WMI scan end, not later retries."""
    events = set()
    for report in reports:
        for line in report.splitlines():
            fields = line.split()
            if len(fields) < 3 or not fields[0][0].isdigit():
                continue
            if fields[1] in ('scan-start', 'submit', 'completion') or fields[1:] == ['phase', 'wmi-end']:
                events.add((round(float(fields[0]) * 1_000_000), fields[1], tuple(fields[2:])))
    gaps = defaultdict(list)
    pending = {}
    end = None
    for t, event, data in sorted(events):
        if event == 'scan-start':
            end = None
        elif event == 'phase':
            end = t
        elif event == 'submit':
            if len(data) != 7 or data[0] in pending:
                raise ValueError('invalid or repeated submit')
            pending[data[0]] = t, end, data[1]
            end = None
        elif data[0] in pending:
            if len(data) != 3:
                raise ValueError('invalid completion')
            start, previous, length = pending.pop(data[0])
            if length != '128' or previous is None or t - start > 2_000_000:
                continue
            if 0 < start - previous < 2_000_000:
                gaps[int(data[1])].append((start - previous) / 1000)
    return dict(gaps)


def analyze(reports, boot='0'):
    rows = set()
    for report in reports:
        for line in report.splitlines():
            parts = line.split()
            if parts[:2] != ['tx-phase', boot] or len(parts) < 4:
                continue
            if parts[3] in ORDER:
                if len(parts) != 4 + WIDTH[parts[3]]:
                    raise ValueError('truncated or extended event')
                stamp = round(float(parts[2]) * 1_000_000)
                rows.add((stamp, parts[3], tuple(map(int, parts[4:]))))
    starts = {}
    results = {}
    radio = []
    survey = defaultdict(list)
    for t, event, data in sorted(rows, key=lambda row: (row[0], ORDER[row[1]])):
        if event == 'dwell':
            mhz, noise, cycles, busy, tx, rx = data
            if mhz not in (2412, 2437, 2462) or not 0 <= busy <= cycles or cycles == 0:
                raise ValueError('invalid dwell counters')
            survey[mhz].append((t, 100 * busy / cycles, noise, tx, rx))
            continue
        desc = data[0]
        if event == 'context':
            if desc in starts or desc in results:
                raise ValueError('incomplete management history')
            starts[desc] = t
        elif event == 'result':
            start = starts.pop(desc, None)
            if start is None or t - start > 2_000_000:
                raise ValueError('missing or stale context')
            results[desc] = (start, t, data)
        else:
            if desc not in results:
                raise ValueError('unmatched radio record')
            start, end, result = results.pop(desc)
            _, status, ppdu, rssi = data
            if not (0 <= ppdu < 1 << 32 and 0 <= rssi < 1 << 32):
                raise ValueError('out-of-range WMI field')
            if t - end > 10_000 or status != result[1] or bool(ppdu) != result[2]:
                raise ValueError('radio record inconsistent with result')
            radio.append((start / 1_000_000, 'auth' if result[3] else 'assoc',
                          (end - start) / 1000, status, ppdu, rssi))
    if starts or results:
        raise ValueError('partial trace, missing completion or radio event')
    return radio, survey


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', type=Path, nargs='+')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--boot', choices=['0', '-1'], default='0')
    mode.add_argument('--gaps-only', action='store_true',
                      help='use only current-boot scan and submission logs, including pre-dev128')
    args = parser.parse_args()
    reports = [p.read_text() for p in args.reports]
    if args.boot == '0':
        for status, gaps in sorted(scan_gaps(reports).items()):
            print('scan-to-first-auth-ms status', status, 'count', len(gaps),
                  'min/median/max', min(gaps), median(gaps), max(gaps))
    if args.gaps_only:
        raise SystemExit(0)
    radio, survey = analyze(reports, args.boot)
    if args.boot == '0':
        count, missing, extra = coverage(reports)
        print('completion records', count, 'matched', count - len(missing))
        for label, rows in [('completion-only', missing), ('detail-only', extra)]:
            for stamp, kind, desc, status in rows:
                print(label, stamp / 1e6, kind, desc, status)
    print('seconds kind duration_ms status ppdu_raw ack_rssi_raw ack_rssi_s32')
    for record in radio:
        print(*record, s32(record[-1]))
    print('scan_MHz samples busy_percent_min_median_max noise_raw_median')
    for mhz, values in sorted(survey.items()):
        busy = [v[1] for v in values]
        print(mhz, len(values), round(min(busy), 2), round(median(busy), 2),
              round(max(busy), 2), median(v[2] for v in values))
