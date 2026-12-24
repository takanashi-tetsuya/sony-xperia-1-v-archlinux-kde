"""Validate an idle development boot after the settle period. No device access."""
import sys
from pathlib import Path

def check(path):
    lines = [s.removeprefix("audio log 0 ") for s in Path(path).read_text().splitlines()]
    up = next(float(x) for x in lines if x.replace(".", "", 1).isdecimal())
    if up < 60:
        raise ValueError("boot not yet settled")
    for text in ("Slot b: marked successful.", "slot-success inactive", "SubState=dead",
                 "Result=success", "ExecMainStatus=0",
                 "pdx234-session active", "pdx234-display active", "pdx234-audio active",
                 "speaker protection ready", "MUTED_PLAYBACK_COMPLETE", "Amps off True"):
        if text not in lines:
            raise ValueError("missing " + text)
    for side in "LR":
        if lines.count(f"{side} calibration readback OK") != 2:
            raise ValueError(f"incomplete calibration on {side}")
    if any(x.startswith(("failed ", "RuntimeError:")) for x in lines):
        raise ValueError("system or speaker error")
    print(f"{path} uptime {up}s, protected audio and slot B verified")

if __name__ == "__main__":
    if not sys.argv[1:]:
        sys.exit("boot-check.py DEV-HEALTH-LOG ...")
    for arg in sys.argv[1:]:
        check(arg)
