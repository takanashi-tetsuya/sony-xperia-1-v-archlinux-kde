"""Compare filtered USB samples from the same Xperia boot, no device access."""
import sys
from pathlib import Path


def require(value, message):
    if not value:
        raise ValueError(message)


def number(lines, key):
    prefix = key + ("=" if key == "series" else " ")
    line, = [line for line in lines if line.startswith(prefix)]
    return int(line.removeprefix(prefix))


def read(path):
    lines = Path(path).read_text().splitlines()
    for item in ('zram-swap masked', 'ufs-boot-lpm masked', 'ufs-boot-lpm-release masked',
                 'rtc-offset masked', 'rtc-offset-sync masked',
                 'systemd-zram-setup@zram0.service active exited success',
                 'dev-zram0.swap active active success', 'generator swap present',
                 'disksize 4294967296', 'initstate 1',
                 'pdx234-clock.service active exited success',
                 'systemd-timesyncd.service active running success',
                 'storage errors 0'):
        require(item in lines, item)
    require(any(line.startswith('comp_algorithm [zstd]') for line in lines), 'compression')
    require(any(line.startswith('zram-kib 4194300 ') and line.endswith('prio 100')
                for line in lines), 'swap')
    start = lines.index('host 1d84000.ufshc')
    host = lines[start:]
    for flag in ('clkscale_enable 1', 'clkgate_enable 1', 'power/control auto'):
        require(flag in host, flag)
    require(number(host, 'auto_hibern8') > 0, 'Hibern8')
    return lines, number(host, 'power/runtime_suspended_time')


def main(before, after):
    early, idle0 = read(before)
    final, idle = read(after)
    require(number(early, 'series') == number(final, 'series'), 'mixed builds')
    elapsed = number(final, 'uptime') - number(early, 'uptime')
    require(elapsed >= 10 and idle > idle0, 'UFS did not demonstrate runtime suspend')
    for key in ('rtc', 'epoch'):
        require(abs(number(final, key) - number(early, key) - elapsed) <= 3, key)
    require('Slot b: marked successful.' in final, 'B slot')
    require('slot-success.service inactive dead success' in final, 'confirmation service')
    if any(line.startswith('Slot b: pending') for line in early):
        require('B slot confirmed' in final, 'B confirmation missing')
    print('UFS suspended delta (ms)', idle - idle0, 'elapsed (s)', elapsed)
    print('clock restore', 'Xperia clock restored' in early,
          'sync and save', {'SNTP synchronized', 'clock anchor present'} <= set(final))
    print('ZRAM, UFS, elapsed time and B slot verified')


if __name__ == '__main__':
    main(*sys.argv[1:])
