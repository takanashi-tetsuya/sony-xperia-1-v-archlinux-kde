"""Validate two boots' redacted PDX234 status snapshots and interface-bound HTTPS."""
from pathlib import Path
import sys


def require(condition, message):
    if not condition:
        raise ValueError(message)


def value(lines, key):
    found, = (int(line[len(key):]) for line in lines if line.startswith(key))
    return found


def verify(before, early, later, health, connection):
    for token in ('SNTP synchronized', 'Xperia clock saved', 'clock anchor present',
                  'Slot b: marked successful.'):
        require(token in before, 'missing earlier boot result ' + token)
    require(value(before,'series=') != value(early,'series=') == value(later,'series='),
            'need different before and matching test builds')
    require('SNTP synchronized' not in early, 'need a pre-network sample')
    require('Xperia clock restored' in early and 'clock anchor present' in early, 'offline restore')
    ticks = value(early, 'rtc ') - value(before, 'rtc ')
    drift = value(early, 'epoch ') - value(before, 'epoch ') - ticks
    require(ticks > 0 and abs(drift) <= 3, 'unexpected RTC delta')
    for token in ('radio legacy masked', 'radio rules staged', 'shannon ports 0',
                  'radio bluez adapter 1 fallback-match 1',
                  'rpc local-exe 1 local-lib 1 restarts 0',
                  'Slot b: marked successful.', 'storage errors 0'):
        require(token in later, 'missing live result ' + token)
    require(any(row.startswith('radio wifi fallback-needed 1 current-matches 1 ') for row in later),
            'wireless station identity')
    for token in ('hexagonrpcd@adsp active', 'iio-sensor-proxy active', 'pdx234-audio active',
                  'speaker protection ready', 'HasAccelerometer yes', 'HasAmbientLight yes',
                  'HasProximity yes', 'ModemManager active', 'xperia-ims active'):
        require(token in health, token)
    for token in ('wifi connected', 'wifi-link 1', 'wifi-https 0 204'):
        require(token in connection, token)
    print('RTC elapsed seconds', ticks, 'delta error seconds', drift)
    print('New FastRPC ELF pair, sensor capabilities, audio and Wi-Fi checks passed')


if __name__ == '__main__':
    verify(*(Path(p).read_text().splitlines() for p in sys.argv[1:]))
