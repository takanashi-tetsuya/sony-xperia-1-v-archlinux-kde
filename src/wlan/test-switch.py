"""A successful first join must not hide a later timeout or partial trace."""
from pathlib import Path
from runpy import run_path

measure = run_path(str(Path(__file__).with_name('analyze-switch.py')))['measure']
state = """boot -1 journal 0 count 1
100 activate
boot 0 journal 0 count 9
6 activate
7 address
10 activate
10.13 credential-present
12.23 auth-tx
12.33 auth-tx
12.55 dhcp4
12.61 address
association 1
ipv4 1"""
trace = """join-journal 0 0
join 0 6.1 target first
join 0 6.7 associated
join 0 12.23 target peer-changed 1 local-changed 0
join 0 12.33 target peer-changed 0 local-changed 0
join 0 12.52 associated
join -1 12.53 associated
driver-journal 0
14.0 scan-end 0
13.0 scan-start 95
12.23 submit 0 128
12.22 scan-end 0
11.22 scan-start 95
11.18 scan-end 0
10.18 scan-start 95
6.2 submit 0 128"""
assert measure(state, trace) == {
    'activation_to_address_ms': 2610, 'credentials_to_tx_ms': 2100,
    'scans_channels_ms': [(95, 1000), (95, 1000)],
    'tx_to_associated_ms': 290, 'tx_to_address_ms': 380}
for a, b in [(state.replace('ipv4 1', 'ipv4 0'), trace),
             (state.replace('12.23', '11.23'), trace),
             (state + '\n13 disconnect', trace),
             (state, trace.replace('peer-changed 1', 'peer-changed 0')),
             (state, trace.replace('scan-end 0', 'scan-end 1')),
             (state, trace.replace('11.22 scan-start', '11.22 omitted')),
             (state, trace.replace('12.22 scan-end', '12.22 omitted'))]:
    try:
        measure(a, b)
    except ValueError:
        continue
    raise AssertionError('accepted invalid pair')
print('Peer switch, repeated auth, wrong boot, interrupted and incomplete traces OK')
