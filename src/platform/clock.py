"""Preserve offline elapsed time on a PMIC RTC whose epoch Linux can't set."""
import json
import os
import sys
import time
from pathlib import Path

RTC = Path('/sys/class/rtc/rtc0/since_epoch')
SYNCED = Path('/run/systemd/timesync/synchronized')
STATE = Path('/var/lib/pdx234-clock')
ANCHOR = STATE / 'anchor'
OLD = Path('/var/lib/rtc-offset/offset')
MIN_TIME = 1735689600
MAX_TIME = 4102444800


def estimate(now, rtc, anchor):
    unix, counter = anchor
    if not (MIN_TIME <= unix < MAX_TIME and 0 <= counter <= rtc):
        return None
    result = unix + rtc - counter
    if now + 1 < result < MAX_TIME and result <= now + 366 * 86400:
        return result
    return None


def restore(now, rtc):
    if SYNCED.exists():
        return 'already-synchronized'
    if ANCHOR.exists():
        anchor = json.loads(ANCHOR.read_text())
    elif OLD.is_file() and not OLD.is_symlink() and OLD.stat().st_uid == 0:
        # Migrate forward without ever changing the old root's saved state.
        anchor = [rtc + int(OLD.read_text()), rtc]
    else:
        return 'no-anchor'
    value = estimate(now, rtc, anchor)
    if value is None:
        return 'kept-system-clock'
    if not SYNCED.exists() and time.time() < value:
        time.clock_settime(time.CLOCK_REALTIME, value)
        return 'restored'
    return 'kept-system-clock'


def save(now, rtc):
    if not SYNCED.exists() or not MIN_TIME <= now < MAX_TIME:
        return 'awaiting-sync'
    tmp = STATE / 'anchor.tmp'
    with tmp.open('w') as f:
        json.dump([now, rtc], f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, ANCHOR)
    fd = os.open(STATE, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return 'saved'


if __name__ == '__main__':
    action = {'restore': restore, 'save': save}[sys.argv[1]]
    try:
        print('Xperia clock', action(int(time.time()), int(RTC.read_text())))
    except (OSError, TypeError, ValueError):
        print('Xperia clock unavailable, deferring to timesyncd')
