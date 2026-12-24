"""Time completed ath12k scan requests in one continuous driver log window.

The request span includes time back on the serving channel. A nearby NM
marker gives timing only, not the identity of the original caller.
"""
import argparse
from pathlib import Path
from statistics import median


def measure(trace, since):
    lines = trace.splitlines()
    if lines.count('driver-journal 0') != 1:
        raise ValueError('expected one current-boot driver report')
    events = []
    markers = []
    for line in lines:
        fields = line.split()
        if len(fields) != 3:
            continue
        if fields[1] in ('scan-start', 'scan-end'):
            events.append((float(fields[0]), fields[1], int(fields[2])))
        if fields[0] == 'nm-scan' and fields[2] in ('scan-disconnected', 'scan-other'):
            markers.append(float(fields[1]))
    events.sort()
    if not events or events[0][0] > since:
        raise ValueError('window starts before retained history')
    spans = []
    start = None
    for t, kind, value in events:
        if t < since:
            continue
        if kind == 'scan-start':
            if start is not None:
                raise ValueError('scan end missing')
            start, channels = t, value
        elif start is not None:
            if value != 0 or t <= start:
                raise ValueError('interrupted or inconsistent scan')
            spans.append((start, t, channels))
            start = None
        elif spans:
            raise ValueError('scan start missing')
    if not spans:
        raise ValueError('no complete scans')
    full = [(a, b) for a, b, channels in spans if channels == 95]
    gaps = [a - previous for (_, previous), (a, _) in zip(full, full[1:])]
    return dict(completed=len(spans), full=len(full), first=spans[0][0], last=spans[-1][1],
                full_seconds=round(sum(b - a for a, b in full), 3),
                median_full_gap=round(median(gaps), 3) if gaps else None,
                near_nm=sum(any(0 <= a - m <= .1 for m in markers) for a, _ in full),
                trailing_start=start)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('since', type=float, help='monotonic seconds within the retained window')
    args = parser.parse_args()
    print(measure(args.trace.read_text(), args.since))
