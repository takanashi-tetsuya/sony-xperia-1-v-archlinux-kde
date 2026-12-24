from pathlib import Path
from runpy import run_path

measure = run_path(str(Path(__file__).with_name('scan-window.py')))['measure']
trace = """driver-journal 0
nm-scan 3.00 scan-other
nm-scan 20.03 select-network
nm-scan 20.06 scan-other
30.00 scan-start 95
27.05 scan-end 0
20.05 scan-start 95
10.05 scan-end 0
3.05 scan-start 95
2.00 scan-end 0
1.00 scan-start 1"""
assert measure(trace, 1.5) == dict(completed=2, full=2, first=3.05, last=27.05,
                                  full_seconds=14.0, median_full_gap=10.0, near_nm=1,
                                  trailing_start=30.0)
for text in [trace.replace('10.05 scan-end 0', ''), trace.replace('27.05 scan-end 0', '27.05 scan-end 1'),
             trace.replace('1.00 scan-start 1', ''), trace + '\n' + trace]:
    try:
        measure(text, 1.5)
    except ValueError:
        continue
    raise AssertionError('incomplete scan window accepted')
