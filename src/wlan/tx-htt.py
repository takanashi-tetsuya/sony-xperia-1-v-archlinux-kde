"""Validate redacted WCN7850 HTT replies from one boot and compare adjacent samples.

These are radio-wide counters taken AFTER an auth completion. They include
unrelated activity. They cannot identify one particular frame on the air.
"""
import argparse
import warnings
from collections import defaultdict
from pathlib import Path


KEYS = 'queued reaped paused flush abort timeout resets ack_failed expired retry coex_valid coex_abort total_ota data_ota'.split()
WIDTH = {'httreq': 2, 'httfail': 2, 'httdone': 1, 'htttx': 2 + len(KEYS)}


def review(report, boot='0'):
    by_id = defaultdict(dict)
    for line in report.splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[:2] != ['tx-phase', boot] or parts[3] not in WIDTH:
            continue
        kind = parts[3]
        if len(parts) != WIDTH[kind] + 4:
            raise ValueError('unexpected HTT width')
        seq, *values = map(int, parts[4:])
        if not 1 <= seq <= 20 or kind in by_id[seq]:
            raise ValueError('invalid sequence or duplicate HTT record')
        if kind == 'htttx' and (values[0] > 255 or any(not 0 <= x < 2**32 for x in values)):
            raise ValueError('invalid counter')
        if kind == 'httreq' and values[0] not in (0, 1):
            raise ValueError('invalid status')
        by_id[seq][kind] = (float(parts[2]), *values)
    previous = None
    for seq, item in sorted(by_id.items()):
        if set(item) != {'httreq', 'htttx', 'httdone'}:
            yield seq, 'send-failed' if 'httfail' in item else 'incomplete', {}
            previous = None
            continue
        start, status = item['httreq']
        stamp, radio, *values = item['htttx']
        end, = item['httdone']
        if not start <= stamp <= end:
            raise ValueError('inconsistent timestamps')
        current = dict(zip(KEYS, values, strict=True))
        if current['coex_valid'] not in (0, 1):
            warnings.warn('Non-boolean coex validity field. Ignoring coex counters. '
                          'Verify firmware layout before interpreting adjacent OTA fields.',
                          RuntimeWarning, stacklevel=2)
        delta = {}
        if previous:
            last, then, mac, prior = previous
            if (last + 1 == seq and then <= start and mac == radio and
                    current['resets'] == prior['resets']):
                comparable = set(KEYS) - {'coex_valid'}
                if current['coex_valid'] != 1 or prior['coex_valid'] != 1:
                    comparable.remove('coex_abort')
                if all(current[k] >= prior[k] for k in comparable):
                    delta = {k: current[k] - prior[k] for k in KEYS if k in comparable}
        previous = seq, end, radio, current
        yield seq, status, delta


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('--boot', choices=['0', '-1'], default='0')
    args = parser.parse_args()
    samples = list(review(args.trace.read_text(), args.boot))
    if not samples:
        parser.error('no HTT observations for this boot')
    for seq, status, delta in samples:
        print(seq, status, delta or 'no comparable interval')
