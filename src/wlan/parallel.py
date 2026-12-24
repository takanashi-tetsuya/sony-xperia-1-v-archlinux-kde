"""Development-only WCN7850 detach trial for a single guarded RTC cycle."""
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import time

state = Path('/run/pdx234-parallel')
bdf = '0000:01:00.0'
endpoint = Path('/sys/bus/pci/devices') / bdf
driver = Path('/sys/bus/pci/drivers/ath12k_wifi7_pci')
compatible = Path('/sys/firmware/devicetree/base/compatible')
service = 'pdx234-wifi-rebind.service'
events = ('pre', 'detaching', 'detached', 'binding', 'bound')


def mark(name):
    (state / name).write_text(str(time.monotonic_ns()))


def command(*args):
    return subprocess.check_output(args, timeout=2, text=True, stderr=subprocess.DEVNULL).strip()


def identity():
    return (b'sony,pdx234' in compatible.read_bytes().split(b'\0')
            and '1c00000.pcie' in endpoint.resolve(strict=True).parts
            and (endpoint / 'vendor').read_text().strip() == '0x17cb'
            and (endpoint / 'device').read_text().strip() == '0x1107')


def bound():
    return (endpoint / 'driver').resolve(strict=True) == driver.resolve(strict=True)


def eligible():
    if not identity() or not bound() or not (driver / 'bind').exists():
        return 1
    if (endpoint / 'power/wakeup').read_text().strip() != 'disabled':
        return 2
    if command('systemctl', 'is-active', 'pdx234-pm-return.timer') != 'active':
        return 3
    if command('busctl', '--system', 'get-property', 'org.freedesktop.NetworkManager',
               '/org/freedesktop/NetworkManager', 'org.freedesktop.NetworkManager',
               'State') != 'u 10':  # NM_STATE_ASLEEP
        return 4
    interfaces = list((endpoint / 'net').iterdir())
    if len(interfaces) != 1 or not (interfaces[0] / 'phy80211').exists():
        return 5
    # NM may leave a disconnected station administratively UP. Reject
    # live carrier, AP/P2P mode or any ambiguous nl80211 result.
    iface = interfaces[0]
    info = command('iw', 'dev', iface.name, 'info')
    if 'type managed' not in {line.strip() for line in info.splitlines()}:
        return 6
    if command('iw', 'dev', iface.name, 'link') != 'Not connected.':
        return 7
    flags = int((iface / 'flags').read_text(), 0)
    if flags & 1 and (iface / 'carrier').read_text().strip() != '0':
        return 8
    return 0


def detach():
    request = state / 'request'
    if not request.exists() or (state / 'pending').exists():
        return
    expires = int(request.read_text())
    request.unlink()
    if time.monotonic_ns() > expires:
        return
    mark('pre')
    try:
        reason = eligible()
    except (OSError, ValueError, subprocess.SubprocessError):
        reason = 9
    if reason:
        (state / 'skip').write_text(str(reason))
        return
    # Record recovery intent before the sysfs operation. ExecStopPost also
    # runs on aborted suspend. Do not remove the endpoint or its suppliers.
    mark('pending')
    mark('detaching')
    (driver / 'unbind').write_text(bdf)
    if not (endpoint / 'driver').is_symlink():
        mark('detached')


def restore():
    pending = state / 'pending'
    if not pending.exists():
        return
    if not identity():
        raise RuntimeError('endpoint changed')
    if not (endpoint / 'driver').is_symlink():
        mark('binding')
        (driver / 'bind').write_text(bdf)
    if not bound():
        raise RuntimeError('wrong driver')
    mark('bound')
    pending.unlink()


def idle_station():
    # Never choose unbind for a connected station or a soft-blocked radio.
    if not identity() or not bound():
        return False
    interfaces = list((endpoint / 'net').iterdir())
    if len(interfaces) != 1:
        return False
    iface = interfaces[0]
    radios = list((iface / 'phy80211').glob('rfkill*'))
    return (len(radios) == 1 and (radios[0] / 'state').read_text().strip() == '1'
            and command('iw', 'dev', iface.name, 'link') == 'Not connected.')


def arm():
    state.mkdir(mode=0o700, exist_ok=True)
    if (state / 'pending').exists():
        raise RuntimeError('unresolved previous trial')
    for name in (*events, 'skip', 'request'):
        (state / name).unlink(missing_ok=True)
    (state / 'request').write_text(str(time.monotonic_ns() + 10_000_000_000))


def disarm():
    (state / 'request').unlink(missing_ok=True)


def report(wake):
    # Give the separate unit time to finish. Never delay the display poll.
    deadline = time.monotonic() + 3
    while (state / 'pending').exists() and time.monotonic() < deadline:
        time.sleep(.05)
    result = {'pending': (state / 'pending').exists()}
    if result['pending']:
        # Recovery even if queuing the unit in ExecStopPost failed.
        subprocess.run(['systemctl', '--no-block', 'start', service], timeout=2, check=False)
    if (state / 'skip').exists():
        result['skip'] = int((state / 'skip').read_text())
    for name in events:
        if (state / name).exists():
            result[name] = round(int((state / name).read_text()) / 1e6 - wake, 2)
    return result


if __name__ == '__main__':
    os.umask(0o077)
    if not state.is_dir():
        sys.exit(0)
    with (state / 'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        {'pre': detach, 'restore': restore}[sys.argv[1]]()
