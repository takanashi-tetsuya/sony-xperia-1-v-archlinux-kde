# SPDX-License-Identifier: GPL-2.0-only
"""Private bench only. Return aggregate acceleration changes, never individual samples."""
import ctypes as c
import math
import os
from pathlib import Path
import subprocess
import sys
import time

base = Path('/usr/lib/modules') / os.uname().release / 'libexec'


def measure():
    ssc = c.CDLL(str(base/'rom-sampler.so'))
    glib = c.CDLL('libglib-2.0.so.0')
    obj = c.CDLL('libgobject-2.0.so.0')
    ptr = c.c_void_p
    callback = c.CFUNCTYPE(None, ptr, c.c_float, c.c_float, c.c_float, ptr)
    new = ssc.ssc_sensor_accelerometer_new_sync
    new.argtypes, new.restype = [ptr, ptr], ptr
    start = ssc.ssc_sensor_accelerometer_open_sync
    stop = ssc.ssc_sensor_accelerometer_close_sync
    start.argtypes = stop.argtypes = [ptr, ptr, ptr]
    connect = obj.g_signal_connect_data
    connect.argtypes, connect.restype = [ptr, c.c_char_p, callback, ptr, ptr, c.c_int], c.c_ulong
    obj.g_object_unref.argtypes = [ptr]
    glib.g_main_context_iteration.argtypes = [ptr, c.c_int]
    sensor = new(None, None)
    if not sensor:
        return 1
    prev = None
    count = peak = 0

    @callback
    def sample(_, x, y, z, data):
        nonlocal prev, count, peak
        if prev is not None:
            peak = max(peak, math.dist(prev, (x, y, z)))
            count += 1
        prev = (x, y, z)

    def window():
        nonlocal count, peak
        count = peak = 0
        until = time.monotonic() + 0.55
        while time.monotonic() < until:
            if not glib.g_main_context_iteration(None, 0):
                time.sleep(0.001)
        return count, round(peak * 1000)

    if not connect(sensor, b'measurement', sample, None, None, 0) or not start(sensor, None, None):
        return 2
    try:
        window()
        baseline = window()
        if baseline[0] < 160:
            print('motion sampler unavailable')
            return 3
        if sys.argv[1] in ('rom-feedback', 'rom-tap', 'rom-medium'):
            cmd = ['bash', str(base/'rom-feedback'), 'haptic-pulse']
            if sys.argv[1] != 'rom-feedback':
                cmd[-1] = sys.argv[1]
        else:
            cmd = [str(base/'rom-check')]
        with subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
            during = window()
            code = proc.wait(timeout=2)
        after = window()
        for name, (n, delta) in zip(('control', 'test', 'after'), (baseline, during, after)):
            print('motion', name, 'n', n, 'peak_delta_x1000', delta)
        print('effect command', code)
        return code
    finally:
        stop(sensor, None, None)
        obj.g_object_unref(sensor)


if __name__ == '__main__':
    if sys.argv[1:] not in (['rom-feedback'], ['rom-motion'], ['rom-tap'], ['rom-medium']):
        sys.exit(64)
    sys.exit(measure())
