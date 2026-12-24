"""Local XQ-DQ72 inventory. No ADB, network, flashing or calibration access.
Adapted 2026-12-24 from takanashi-tetsuya/denial-pdx234 local/stock.py at
274f101a186b071956cc31b5f142b3dce678ef8c. Only the TW vendor extent is needed.
"""
import ctypes
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tarfile
import argparse
import os
import tempfile

HERE = Path(__file__).resolve().parent
SINS = {
    'bluetooth': 'f6984d74375c345dbbcd9e2d03dc54d7ad951ecc896086d42583a69520584a14',
    'modem': 'be9782d9b5c7c170f6b9d8253733b7b87ed18d33821897f0a2a07bbe35babc02',
    'super': 'bbb7f1c7dde28db609cee504830138420e1a1b89cee9c12f0b3cdda30180b4f9',
}
# Linear extents from the SHA-256 pinned TW super metadata, in 512-byte sectors.
RANGES = {'vendor': (10866688, 3686536)}


def require(ok, msg):
    if not ok:
        raise SystemExit(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack_sin(folder, name, work):
    """Only materialize the requested partitions. Never extract TAR paths."""
    path = folder / (name + '_X-FLASH-ALL-25B1.sin')
    require(path.is_file(), f'Need {path.name} in {folder}. See firmware/README.md.')
    print('Checking Sony', path.name, flush=True)
    with path.open('rb') as src:
        h = hashlib.sha256()
        for block in iter(lambda: src.read(4 << 20), b''):
            h.update(block)
        require(h.hexdigest() == SINS[name], 'Wrong or damaged Sony file: ' + path.name)
        src.seek(0)
        with tarfile.open(fileobj=src, mode='r:') as archive:
            if name == 'bluetooth':
                (work / name).write_bytes(archive.extractfile('bluetooth.000').read())
                return
            ranges = RANGES if name == 'super' else {name: (0, 0x11c4f * 8)}
            for part, (_, count) in ranges.items():
                with (work / part).open('xb') as f:
                    f.truncate(count * 512)
            decode = ctypes.CDLL('liblz4.so.1').LZ4_decompress_safe
            decode.argtypes = (ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int)
            decode.restype = ctypes.c_int
            for entry in archive:
                if entry.name.endswith('.cms'):
                    continue
                with archive.extractfile(entry) as f:
                    magic, major, _, head, ch, bs, total, chunks, _ = struct.unpack('<I4H4I', f.read(28))
                    require((magic, major, head, ch, bs) == (0xed26ff3a, 1, 28, 12, 4096), 'Unknown SIN')
                    pos = 0
                    for _ in range(chunks):
                        kind, _, blocks, size = struct.unpack('<HHII', f.read(12))
                        data = f.read(size - 12)
                        start, pos = pos, pos + blocks * bs
                        if kind == 0xcac3:
                            continue
                        for part, (sector, count) in ranges.items():
                            base = sector * 512
                            lo, hi = max(start, base), min(pos, base + count * 512)
                            if lo >= hi:
                                continue
                            if kind == 0xcac2:
                                chunk = data * ((hi - lo) // 4)
                            elif kind == 0xcac1:
                                chunk = data[lo-start:hi-start]
                            else:
                                require(kind == 0xcac5 and blocks * bs <= 512 << 20, 'Unknown Sony chunk')
                                buf = ctypes.create_string_buffer(blocks * bs)
                                require(decode(data, buf, len(data), len(buf)) == len(buf), 'Invalid LZ4 data')
                                chunk = buf[lo-start:hi-start]
                            require(len(chunk) == hi - lo, 'Short SIN')
                            with (work / part).open('r+b') as out:
                                out.seek(lo - base)
                                out.write(chunk)
                    require(pos == total * bs, 'Incomplete SIN')


# The four files are contiguous in the pinned FAT images. Check each digest too.
FAT = {
    'hmtbtfw20.tlv': ('bluetooth', 176128, 230844),
    'hmtnv20.b31': ('bluetooth', 1060864, 9042),
    'amss20.bin': ('modem', 56913920, 6135872),
    'phy_ucode20.elf': ('modem', 68988928, 299628),
}


def entries(path):
    return {name: digest for digest, name in
            (line.split() for line in path.read_text().splitlines())}


def fat_files(stream):
    """Read the IMAGE directory of this exact modem FAT16 volume (including VFAT long names)."""
    boot = stream.read(512)
    bps, spc, reserved, fats, count, _, _, sectors = struct.unpack_from('<HBHBHHBH', boot, 11)
    require((bps, spc, count, sectors) == (4096, 4, 512, 21), 'Unexpected FAT16 layout')
    stream.seek(reserved * bps)
    table = stream.read(sectors * bps)
    stream.seek((reserved + fats * sectors) * bps)
    root = stream.read(count * 32)
    base = stream.tell()

    def chain(cluster):
        seen = set()
        while cluster < 0xfff8:
            require(2 <= cluster < len(table)//2 and cluster not in seen, 'Invalid FAT chain')
            seen.add(cluster)
            stream.seek(base + (cluster - 2) * spc * bps)
            yield stream.read(bps * spc)
            cluster = struct.unpack_from('<H', table, cluster * 2)[0]

    def directory(data):
        parts = []
        for i in range(0, len(data), 32):
            rec = data[i:i+32]
            if rec[0] == 0:
                break
            if rec[0] == 0xe5:
                parts.clear()
                continue
            if rec[11] == 0x0f:
                if rec[0] & 0x40:
                    parts.clear()
                parts.insert(0, rec[1:11] + rec[14:26] + rec[28:32])
                continue
            if rec[11] & 8:
                parts.clear()
                continue
            name = rec[:8].rstrip() + b'.' + rec[8:11].rstrip()
            if parts:
                text = b''.join(parts).decode('utf-16le').split('\0')[0]
                parts.clear()
            else:
                text = name.rstrip(b'.').decode('ascii', 'replace')
            yield text.lower(), struct.unpack_from('<HI', rec, 26)

    first, _ = dict(directory(root))['image']
    index = dict(directory(b''.join(chain(first))))
    for name, digest in entries(HERE/'modem.sha256').items():
        cluster, size = index[name]
        data = b''.join(chain(cluster))[:size]
        require(len(data) == size and sha(data) == digest, f'Unexpected modem file {name}')
        yield name, data


def collect(folder, work, stage):
    for name in SINS:
        unpack_sin(folder, name, work)
    debugfs = shutil.which('debugfs') or '/usr/sbin/debugfs'
    for path, expected in entries(HERE/'vendor.sha256').items():
        if Path(path).name in FAT:
            part, offset, length = FAT[Path(path).name]
            with (work/part).open('rb') as fd:
                fd.seek(offset)
                data = fd.read(length)
        else:
            data = subprocess.check_output([debugfs, '-R', 'cat /' + path, work/'vendor'],
                                           timeout=45, stderr=subprocess.DEVNULL)
        require(sha(data) == expected, 'Vendor file mismatch: ' + path)
        dest = stage/'vendor'/path
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(data)
    image = stage/'vendor/firmware_mnt/image'
    with (work/'modem').open('rb') as fd:
        for name, data in fat_files(fd):
            (image/name).write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sin_directory', type=Path)
    parser.add_argument('--save', action='store_true', help='Keep verified files in build/local-stock')
    args = parser.parse_args()
    os.umask(0o077)
    dest = HERE.parent/'build/local-stock'
    dest.parent.mkdir(exist_ok=True)
    if args.save:
        require(not os.path.lexists(dest), 'Refusing to replace an existing local-stock')
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        work = Path(temp)
        stage = work/'stage'
        collect(args.sin_directory, work, stage)
        print('Verified', sum(1 for p in stage.rglob('*') if p.is_file()), 'stock files')
        if args.save:
            stage.rename(dest)
            print('Saved to build/local-stock')


if __name__ == '__main__':
    main()
