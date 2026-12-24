"""Compare repeated redacted snapshots from a single boot, not across reboots."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import re
import statistics


def context_times(reports, boot):
    """Measure WMI context to result, including the previous boot after recovery."""
    events = set()
    for text in reports:
        for line in text.splitlines():
            fields = line.split()
            if len(fields) == 11 and fields[:2] == ['tx-phase', boot] and fields[3] in ('context', 'result'):
                events.add((float(fields[2]), fields[3], tuple(map(int, fields[4:]))))
    starts = {}
    durations = defaultdict(list)
    for stamp, event, data in sorted(events):
        desc = data[0]
        if event == 'context':
            if desc in starts:
                raise ValueError('descriptor reused before result')
            starts[desc] = stamp
            continue
        start = starts.pop(desc, None)
        if start is None or stamp - start > 2:
            raise ValueError('missing or stale context')
        durations['auth' if data[3] else 'assoc', data[1]].append(round((stamp-start)*1000, 3))
    if starts or not durations:
        raise ValueError('missing results or empty event window')
    return durations


def review(reports):
    # Repeated reads overlap, and journalctl may return newest-first.
    records = set()
    for report in reports:
        for row in report.splitlines():
            event = re.fullmatch(r'(?:join 0 |tx-phase 0 )?(\d+\.\d+) (context|result|submit|completion|assoc-submit|assoc-complete) ((?:-?\d+ ){1,6}-?\d+)',row)
            if event:
                records.add((float(event[1]), event[2], tuple(map(int,event[3].split()))))
    queue = {}
    counts = Counter()
    durations = defaultdict(list)
    samples = Counter()
    for stamp, key, data in sorted(records):
        ident = data[0]
        if key in ('context', 'result'):
            if key == 'context':
                _, started, up, scan, reg, pending, mgmt = data
                samples['begin', started, up, scan, reg, pending, mgmt] += 1
            else:
                _, status, nonzero, auth, scan, reg, pending = data
                samples['end', 'auth' if auth else 'assoc', status, nonzero, scan, reg, pending] += 1
            continue
        kind = 'assoc' if key.startswith('assoc-') else 'auth'
        if key.endswith('submit'):
            if ident in queue:
                counts['overwritten'] += 1
            queue[ident] = (stamp, kind)
            continue
        start, paired = queue.pop(ident, (None,None))
        if not paired or kind != paired or stamp-start > 2:
            counts['unpaired'] += 1
            continue
        durations[kind,data[1],data[2]].append(round((stamp-start)*1000,3))
    counts['pending'] += len(queue)
    return durations, samples, counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', type=Path, nargs='+')
    parser.add_argument('--phase-boot', choices=['0', '-1'], help='measure context to result only')
    args = parser.parse_args()
    reports = [p.read_text() for p in args.reports]
    if args.phase_boot is not None:
        print('Type, status, count, min/median/max ms')
        for key, values in sorted(context_times(reports, args.phase_boot).items()):
            print(*key, len(values), min(values), statistics.median(values), max(values))
        raise SystemExit(0)
    times, samples, counts = review(reports)
    print('Unmatched', dict(counts))
    print('Type, status, ACK, count, min/median/max ms')
    for key, values in sorted(times.items()):
        print(*key,len(values),min(values),statistics.median(values),max(values))
    print('begin started up scan 11d pending_data pending_mgmt')
    print('end type status ppdu_nonzero scan 11d pending_data')
    for key, number in sorted(samples.items()):
        print(*key, 'count', number)
