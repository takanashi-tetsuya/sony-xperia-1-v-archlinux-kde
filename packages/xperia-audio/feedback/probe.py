"""Bench-only protected feedback test. Never store or export samples."""
import collections
import math
import os
from pathlib import Path
import re
import signal
import struct
import subprocess as sp
import sys
import time

RATE = 48000
FREQ = (750, 1250)
FRAMES = 1920
ROUTE = "MultiMedia4 Mixer Xperia_VMON"
ARM = Path("/sys/module/snd_soc_cs35l45/parameters/vmon_arm")
blocks = collections.deque()


def pulse():
    # Single finite 320 ms burst. Peak 1/64 of full scale. 20 ms ramps.
    length = 8 * FRAMES
    for start in range(0, length, 960):
        data = bytearray()
        for n in range(start, start + 960):
            gain = 512 * min(1, n / 960, (length - 1 - n) / 960)
            data += struct.pack("<hh", *(round(gain * math.sin(math.tau*f*n/RATE)) for f in FREQ))
        yield bytes(data)


def metrics(data):
    if len(data) % (FRAMES * 8) or not data:
        raise ValueError("incomplete period")
    result = []
    for side in range(2):
        stream = [((v & 0xffffff) ^ 0x800000) - 0x800000
                  for (v,) in struct.iter_unpack("<I", data[side*4:])][::2]
        peak = max(map(abs, stream))
        rms = math.sqrt(sum(x*x for x in stream)/len(stream))
        tones = []
        for f in FREQ:
            step = 2*math.cos(math.tau*f/RATE)
            best = 0
            for start in range(0, len(stream), FRAMES):
                a = b = 0
                for x in stream[start:start+FRAMES]:
                    a, b = x + step*a - b, a
                best = max(best, a*a+b*b-step*a*b)
            tones.append(round(2*math.sqrt(best)/FRAMES, 2))
        result.append((peak, round(rms, 2), *tones))
    return result


def capture(device, seconds, cal, player, stimulate):
    args = ["arecord", "-q", "-D", f"hw:0,{device}", "-t", "raw", "-f", "S24_LE",
            "-r48000", "-c2", "--period-size=1920", "--buffer-size=7680",
            "--fatal-errors", "-s", str(int(seconds*RATE))]
    # Anonymous memory avoids pipe backpressure while checking the running PCM.
    with os.fdopen(os.memfd_create("feedback"), "w+b") as output:
        rec = sp.Popen(args, stdout=output, stderr=sp.PIPE, stdin=sp.DEVNULL)
        try:
            if stimulate:
                deadline = time.monotonic() + 1.0
                while os.fstat(output.fileno()).st_size < FRAMES*16:
                    need(time.monotonic() < deadline and rec.poll() is None, "capture stalled")
                    time.sleep(.01)
                state = Path(f"/proc/asound/card0/pcm{device}c/sub0/status").read_text()
                need("RUNNING" in state and player.poll() is None, "inactive PCM")
                check_active(cal)
                for side in "LR":
                    setmix(side + " Digital PCM Volume", 385)  # -6 dB
                need(rec.poll() is None and player.poll() is None, "stream lost")
                blocks.extend(pulse())
            _, err = rec.communicate(timeout=3)
            need(rec.returncode == 0 and not err, "arecord " + err[:160].decode(errors="replace"))
            need(not blocks, "burst was not consumed")
        finally:
            blocks.clear()
            if rec.poll() is None:
                rec.kill()
                rec.wait()
            if stimulate:
                for side in "LR":
                    setmix(side + " Digital PCM Volume", 0)
        need(output.tell() == int(seconds*RATE)*8, "frame count")
        output.seek(0)
        result = metrics(output.read())
        print("stimulus" if stimulate else "silent", "peak rms 750Hz 1250Hz", result, flush=True)
        return result


def feedback(cal, player):
    matches = re.findall(r"^00-(\d+): .*MultiMedia4 Capture.*capture 1\s*$",
                         Path("/proc/asound/pcm").read_text(), re.M)
    need(len(matches) == 1 and int(matches[0]) == 3, "missing dedicated FE")
    need(ARM.read_text().strip() == "N", "unexpected arm")
    need(ctl(ROUTE) in ("off", "off,off"), "feedback busy")
    for side in "LR":
        need(ctl(side+" ASP_TX1 Source") == "3", "VMON not selected")
        need(ctl(side+" Digital PCM Volume") == "0", "not muted")
    try:
        setmix(ROUTE, "on")
        ARM.write_text("1\n")
        quiet = capture(3, .4, cal, player, False)
        need(all(row[0] < 83886 for row in quiet), "excessive silent level")
        check_active(cal)
        if sys.argv[1:] == ["tone"]:
            capture(3, 1.6, cal, player, True)
        check_active(cal)
    finally:
        ARM.write_text("0\n")
        setmix(ROUTE, "off")


def bench():
    need(sys.argv[1:] in (["quiet"], ["tone"]), "mode")
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGHUP, interrupt)
    need(Path("/run/pdx234-speaker-ready").is_file(), "protection not ready")
    need(ctl("Voice Call Switch") == "off", "voice path active")
    disconnect_restored_route()
    idle_path()
    with awake():
        for side in "LR":
            need(ctl(side+" "+PA) == "off" and ctl(side+" "+PRE) == "on", "preload")
        cal = factory()
        protected(cal)
        idle_path()
        for side in "LR":
            need(ctl(side+" "+PA) == "off" and ctl(side+" Digital PCM Volume") == "0",
                 "output did not stop")
        print("feedback test complete")
