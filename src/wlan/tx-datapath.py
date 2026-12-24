"""Decode a single redacted WCN7850 device_dp_stats snapshot per input."""
import argparse
from pathlib import Path
import re


def decode(text):
    sizes = {'tx_wbm_rel_source': 5, 'tqm_rel_reason': 15, 'fw_tx_status': 7,
             'tx_enqueued': 4, 'tx_completed': 4}
    rows = {}
    for line in text.splitlines():
        if not line.startswith('datapath '):
            continue
        _, key, *fields = line.split()
        if key in rows:
            raise ValueError('duplicate row or mixed snapshots')
        if key == 'pending':
            if len(fields) != 2 or fields[0] != '0' or not fields[1].isdecimal():
                raise ValueError('expected one radio')
            rows[key] = int(fields[1])
            continue
        if len(fields) != sizes.get(key) or not all(
                re.fullmatch(rf'{i}:[0-9]+', value) for i, value in enumerate(fields)):
            raise ValueError('unexpected histogram shape')
        rows[key] = [int(value.split(':')[1]) for value in fields]
    if rows.keys() != set(sizes) | {'pending'}:
        raise ValueError('incomplete snapshot')

    # wifi7/dp_tx.c counts info0[16:13] before dispatching FW completions.
    # The indices mean something different for FW, so remove them bin by bin.
    src = rows['tx_wbm_rel_source']
    fw = rows['fw_tx_status']
    tqm = rows['tqm_rel_reason']
    if src[1] or src[2] or src[4] or sum(fw) != src[3]:
        raise ValueError('unexpected release source or inconsistent FW totals')
    for i, count in enumerate(fw):
        tqm[i] -= count
    if min(tqm) < 0 or sum(tqm) != src[0]:
        raise ValueError('inconsistent TQM totals')

    # The debugfs read is not atomic. Reject skew, unsupported completion
    # paths and counter wraps rather than inventing additional drops.
    sent = sum(rows['tx_enqueued'])
    completed = sum(rows['tx_completed'])
    if sent != sum(src) + rows['pending'] or completed != src[0] + fw[0]:
        raise ValueError('inconsistent queue counters, sample again')
    return dict(enqueued=sent, pending=rows['pending'], tqm_acked=tqm[0],
                tqm_aged=tqm[4], tqm_other=sum(tqm)-tqm[0]-tqm[4],
                fw_ok=fw[0], fw_drop=fw[1], fw_other=sum(fw[2:]))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', type=Path, nargs='+')
    args = parser.parse_args()
    failed = False
    for path in args.reports:
        try:
            print(path.name, decode(path.read_text()))
        except ValueError as error:
            failed = True
            print(path.name, 'skipped', error)
    raise SystemExit(int(failed))
