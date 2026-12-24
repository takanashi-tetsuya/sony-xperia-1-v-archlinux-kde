"""Signal-path identification only. No physical units or safety limits inferred."""
import json
import math
from pathlib import Path


def identify(record):
    if (record['format'] != 'S24_LE' or record['rate_hz'] != 48000
            or record['channels'] != ['L', 'R'] or not record['factory_protection']):
        raise ValueError('unknown acquisition')
    if len(record['burst']) != 2 or len(record['quiet']) < 2:
        raise ValueError('missing controls')
    for rows in [record['burst'], *record['quiet']]:
        if len(rows) != 2:
            raise ValueError('missing channel')
        for row in rows:
            if len(row) != 4 or not all(math.isfinite(x) and x >= 0 for x in row):
                raise ValueError('invalid measurement')
            if not 0 < row[1] <= row[0] < 8388607 or max(row[2:]) > 2*row[0]:
                raise ValueError('invalid level')
    report = {}
    for i, name in enumerate(record['channels']):
        trial = record['burst'][i]
        floor = max(q[i][2+i] for q in record['quiet'])
        target, other = trial[2+i], trial[3-i]
        if not floor or target < 10 * max(other, floor):
            raise ValueError('unresolved tone assignment')
        report[name] = dict(target_hz=(750, 1250)[i],
                            target_over_other_db=round(20*math.log10(target/other), 2) if other else None,
                            target_over_quiet_bin_db=round(20*math.log10(target/floor), 2),
                            peak_dbfs=round(20*math.log10(trial[0]/8388608), 2))
    return report


if __name__ == '__main__':
    data = json.loads(Path(__file__).with_name('baseline.json').read_text())
    print(json.dumps(identify(data), indent=2))
