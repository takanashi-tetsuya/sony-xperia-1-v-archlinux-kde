from pathlib import Path
import runpy

compare = runpy.run_path(str(Path(__file__).with_name('compare-join.py')))['compare']
report = """join-journal -1 0
join -1 0.99 target first
join -1 1.00 auth-try 1
join -1 1.14 assoc-timeout
join -1 2.59 assoc-status 53
join -1 2.60 associated
join-journal 0 0
join 0 9.99 target first
join 0 10.00 auth-try 1
join 0 10.04 associated"""
trace = """2.40 scan-end 0
1.40 scan-start 95
1.01 completion 0 0 1
1.00 submit 0 128 0 30 60 3 1"""
assert compare(trace, report, '-1') == (1600, [(95, 1000)], {
    ('completion', 'ack', 1): 1, ('assoc-timeout',): 1, ('assoc-status','53'): 1})
for invalid, boot in [(trace, '0'), (trace.replace('end 0', 'end 1'), '-1'),
                      (trace.replace('scan-end', 'ignored'), '-1')]:
    try:
        compare(invalid, report, boot)
    except ValueError:
        continue
    raise AssertionError('accepted a mismatched or partial trace')

partial = """1.20 scan-start 95
1.30 scan-start 1
1.35 scan-end 1
""" + trace
total, intervals, events = compare(partial, report, '-1', partial=True)
assert total == 1600 and intervals == [(95, 1000)]
assert events['excluded', 'unpaired scan'] == events['excluded', 'aborted scan'] == 1
