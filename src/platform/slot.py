"""Qualcomm B-slot health check. Only qbootctl may update an unconfirmed boot."""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LABELS = Path('/dev/disk/by-partlabel')
REQUIRED = ('pdx234-display', 'pdx234-session', 'systemd-logind')


def output(*args):
    return subprocess.check_output(args, text=True, timeout=8).strip()


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def bits(attrs):
    return {int(number) for number in re.findall(r'(?<![0-9])[0-9]+(?![0-9])', attrs)}


def classify(a, b, slots):
    require(slots <= {'b'}, 'boot argument disagrees with B')
    require(50 in b and 50 not in a and 55 not in b, 'B is not the unique active bootable slot')
    return 54 in b, sum(1 << (n - 51) for n in (51, 52, 53) if n in b)


def read_status():
    require(Path('/proc/device-tree/model').read_bytes().rstrip(b'\0') == b'Sony Xperia 1 V', 'model')
    boot = (LABELS / 'boot_b').resolve(strict=True)
    source = output('findmnt', '-nro', 'SOURCE', '/usr/lib/modules')
    require(Path(source).resolve(strict=True) == boot, 'module source')
    root = output('findmnt', '-nro', 'FSROOT', '/')
    marker = Path('/etc/pdx234-pacman-v1')
    require(root == '/arch-pdx234' or
            (root == '/arch-pdx234-pacman' and not marker.is_symlink()
             and marker.read_bytes() == b'committed-v1\n'), 'root')
    args = Path('/proc/cmdline').read_text()
    if Path('/proc/bootconfig').exists():
        args += '\n' + Path('/proc/bootconfig').read_text()
    slots = set(re.findall(r'\bandroidboot\.slot_suffix\s*=\s*"?_([ab])\b', args))
    flags = []
    for suffix in 'ab':
        part = (LABELS / ('boot_' + suffix)).resolve(strict=True)
        parent = output('lsblk', '-ndo', 'PKNAME', str(part))
        require(re.fullmatch(r'sd[a-z]+', parent), 'UFS parent')
        table = json.loads(output('sfdisk', '--json', '/dev/' + parent))['partitiontable']
        require(table['label'] == 'gpt', 'partition type')
        row, = [r for r in table['partitions'] if r.get('name') == 'boot_' + suffix]
        require(row['node'] == str(part), 'partition label mismatch')
        flags.append(bits(row.get('attrs', '')))
    return classify(*flags, slots)


def ready():
    if float(Path('/proc/uptime').read_text().split()[0]) < 60:
        return False
    for exe in ('kwin_wayland', 'plasmashell'):
        if subprocess.run(['pgrep', '-u', 'xperia', '-x', exe], stdout=subprocess.DEVNULL).returncode:
            return False
    for unit in REQUIRED:
        if subprocess.run(['systemctl', 'is-active', '--quiet', unit], timeout=5).returncode:
            return False
    return subprocess.run(['systemctl', 'is-system-running', '--quiet'], timeout=5).returncode == 0


def confirm(read, healthy, mark):
    success, retries = read()
    if success:
        return 'already-successful'
    require(retries >= 0 and healthy(), 'boot not proven')
    require(read() == (False, retries), 'slot state changed')
    mark()
    require(read()[0], 'mark did not persist')
    return 'confirmed'


def main(action):
    if action == 'status':
        success, tries = read_status()
        print('Slot b: marked successful.' if success else f'Slot b: pending, retries={tries}')
        return
    require(action == 'confirm', 'unknown request')
    # No metadata writes on an already successful boot, even before login.
    if not read_status()[0]:
        deadline = time.monotonic() + 600
        while not ready():
            require(time.monotonic() < deadline, 'KDE health timeout')
            time.sleep(3)
    result = confirm(read_status, ready, lambda: subprocess.run(
        [str(HERE / 'qbootctl'), '-m', '1'], check=True, timeout=30))
    print('B slot', result, flush=True)


if __name__ == '__main__':
    main(*sys.argv[1:])
