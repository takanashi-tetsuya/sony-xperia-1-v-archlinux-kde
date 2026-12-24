#!/usr/bin/env python3
"""Convert the offline ext4 staging filesystem to Android sparse format."""
import errno
import os
import struct
import sys
from pathlib import Path

BLOCK = 4096
SIZE = 0x717DAA5000


def convert(source, dest):
    if source.stat().st_size != SIZE:
        raise ValueError("wrong model size")
    with source.open("rb") as raw, dest.open("xb") as out:
        out.write(bytes(28))
        count = 0
        pos = 0
        while pos < SIZE:
            try:
                start = os.lseek(raw.fileno(), pos, os.SEEK_DATA)
            except OSError as exc:
                if exc.errno != errno.ENXIO:
                    raise
                start = SIZE
            if start > pos:
                if (start - pos) % BLOCK:
                    raise ValueError("unaligned hole")
                out.write(struct.pack("<HHII", 0xcac3, 0, (start-pos)//BLOCK, 12))
                count += 1
            if start == SIZE:
                break
            end = os.lseek(raw.fileno(), start, os.SEEK_HOLE)
            if end % BLOCK:
                raise ValueError("unaligned extent")
            pos = start
            while pos < end:
                data = os.pread(raw.fileno(), min(end-pos, 16 << 20), pos)
                if not data or len(data) % BLOCK:
                    raise ValueError("short read")
                out.write(struct.pack("<HHII", 0xcac1, 0, len(data)//BLOCK, len(data)+12))
                out.write(data)
                count += 1
                pos += len(data)
        out.seek(0)
        out.write(struct.pack("<I4H4I", 0xed26ff3a, 1, 0, 28, 12, BLOCK, SIZE//BLOCK, count, 0))


if __name__ == "__main__":
    convert(Path(sys.argv[1]), Path(sys.argv[2]))
