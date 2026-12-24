"""Summarize redacted driver events. Status is a firmware result, not the AP decision."""
from collections import Counter
from pathlib import Path
import sys


def summarize(report):
    sent = {}
    outcomes = Counter()
    results = []
    count = Counter()
    # journalctl --grep may reverse the stream. IDs are reused.
    events = (line.split() for line in report.splitlines() if line[:1].isdigit())
    for stamp, stage, *fields in sorted(events, key=lambda event: float(event[0])):
        if stage in ('scan-start', 'scan-end', 'phase', 'phase-kernel', 'priority'):
            continue
        now = float(stamp)
        data = list(map(int, fields))
        count[stage] += 1
        if stage == 'submit':
            ident, _, scan, _, _, _, matches = data
            if ident in sent:
                count['reused'] += 1
            sent[ident] = now
            count['scanning'] += bool(scan)
            count['address_mismatch'] += not matches
        elif stage == 'completion':
            ident, status, ack = data
            outcomes[status] += 1
            count['ack'] += ack
            if ident in sent:
                results.append(round(1000 * (now - sent.pop(ident)), 2))
            else:
                count['unpaired'] += 1
        elif stage == 'receive':
            _, status, cac = data
            count['rx_flagged'] += bool(status or cac)
        else:
            raise ValueError('unknown stage')
    count['pending'] = len(sent)
    return dict(count), dict(outcomes), results


if __name__ == '__main__':
    for f in sys.argv[1:]:
        counts, codes, ms = summarize(Path(f).read_text())
        print(Path(f).name, counts, 'TX status', codes, 'submit to completion (ms)', ms)
