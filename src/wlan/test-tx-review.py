from pathlib import Path
from runpy import run_path

module = run_path(str(Path(__file__).with_name('tx-review.py')))
review = module['review']
context_times = module['context_times']
report = """tx-phase -1 1.001 context 0 1 0 0 1 0 1
tx-phase 0 1.003 context 0 1 0 0 0 0 1
1.004 submit 0 128 0 30 60 3 1
tx-phase 0 1.504 result 0 1 0 1 0 0 0
1.505 completion 0 1 0
1.507 submit 0 128 0 30 60 3 1
1.512 completion 0 0 1
join 0 1.540 assoc-submit 0 0
join 0 1.544 assoc-complete 0 0 1
join -1 2.3 assoc-complete 0 1 0"""
data, samples, errors = review([report, '\n'.join(reversed(report.splitlines()))])
assert data == {('auth', 1, 0): [501], ('auth', 0, 1): [5], ('assoc', 0, 1): [4]}
assert samples == {('begin',1,0,0,0,0,1):1, ('end','auth',1,0,0,0,0):1}
assert not any(errors.values())
previous = 'tx-phase -1 1.501 result 0 1 1 1 0 1 0\n' + report
assert context_times([previous, previous], '-1') == {('auth', 1): [500]}
assert context_times([previous], '0') == {('auth', 1): [501]}
for partial in (report, previous.splitlines()[0], previous.replace('1.501', '4.501'),
                previous + '\ntx-phase -1 1.002 context 0 1 0 0 1 0 1'):
    try:
        context_times([partial], '-1')
    except ValueError:
        continue
    raise AssertionError('accepted incomplete context')
assert review(['1.0 completion 0 1 0'])[2]['unpaired'] == 1
assert review(['1.0 submit 0 128 0 30 60 3 1\n2.0 submit 0 128 0 30 60 3 1'])[2]['overwritten'] == 1
assert review(['1.0 submit 0 128 0 30 60 3 1\n4.0 completion 0 0 1'])[2]['unpaired'] == 1
print('Deduplication, boot boundaries and reused descriptors OK')
