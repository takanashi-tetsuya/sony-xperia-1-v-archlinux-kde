"""Time the latest completed peer switch in paired, redacted dev125 reports.

Run with a matching *-wifi.log and *-driver.log from the same sample.
The network journal has centisecond precision. Never infer an SSID, scan
initiator, packet delivery or Internet access from a local association.
"""
import argparse
from pathlib import Path


def measure(state, trace):
    current = state.partition('boot 0 journal 0 count ')[2]
    if not current or not {'association 1', 'ipv4 1'}.issubset(current.splitlines()):
        raise ValueError('no current connected station with IPv4')
    if not {'driver-journal 0', 'join-journal 0 0'}.issubset(trace.splitlines()):
        raise ValueError('missing driver or join history')
    events = [(float(t), name) for line in current.splitlines()
              if line[:1].isdigit() and len(pair := line.split()) == 2
              for t, name in [pair]]
    activations = [t for t, name in events if name == 'activate']
    if not activations:
        raise ValueError('activation missing')
    start = activations[-1]
    attempt = [(t, name) for t, name in events if t >= start]
    if any(name in ('disconnect', 'auth-timeout', 'assoc-timeout', 'deauth')
           for _, name in attempt):
        raise ValueError('interrupted activation')
    def first(name):
        for t, label in attempt:
            if label == name:
                return t
        raise ValueError('missing ' + name)
    ready, auth, dhcp, address = map(first, ('credential-present', 'auth-tx', 'dhcp4', 'address'))
    joined = [(float(fields[2]), fields[3:]) for row in trace.splitlines()
              if (fields := row.split())[:2] == ['join', '0'] and float(fields[2]) >= start]
    changes = [t for t, event in joined if event[:3] == ['target', 'peer-changed', '1']]
    if len(changes) != 1 or abs(changes[0] - auth) > .02:
        raise ValueError('no matching single peer switch')
    associated, = [t for t, event in joined if event == ['associated']]
    radio = sorted((float(f[0]), f[1], f[2]) for row in trace.splitlines()
                   if row[:1].isdigit() and len(f := row.split()) >= 3
                   and f[1] in ('submit', 'scan-start', 'scan-end') and float(f[0]) >= start)
    tx = next((t for t, name, _ in radio if name == 'submit'), None)
    if tx is None or abs(tx - auth) > .02 or not start <= ready <= tx <= associated <= dhcp <= address:
        raise ValueError('inconsistent timestamps')
    pending = None
    scans = []
    for t, name, value in radio:
        if t >= tx:
            break
        if name == 'scan-start' and pending is None and t >= ready:
            pending = t, int(value)
        elif name == 'scan-end' and pending and value == '0':
            scans.append((pending[1], round((t - pending[0]) * 1000)))
            pending = None
        else:
            raise ValueError('ambiguous or interrupted scan')
    if pending:
        raise ValueError('unclosed scan')
    return {'activation_to_address_ms': round((address-start)*1000),
            'credentials_to_tx_ms': round((tx-ready)*1000), 'scans_channels_ms': scans,
            'tx_to_associated_ms': round((associated-tx)*1000),
            'tx_to_address_ms': round((address-tx)*1000)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state', type=Path)
    parser.add_argument('trace', type=Path)
    args = parser.parse_args()
    print(measure(args.state.read_text(), args.trace.read_text()))
