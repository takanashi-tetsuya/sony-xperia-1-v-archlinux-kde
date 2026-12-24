"""Compare installed kernel modules without comparing link-time build IDs."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys


def normalized(path):
    data = bytearray(subprocess.check_output(['zstd', '-dcq', path]))
    if data[:6] != b'\x7fELF\x02\x01' or data[16:20] != b'\x01\x00\xb7\x00':
        raise ValueError(f'Expected arm64 relocatable object: {path}')
    table, = struct.unpack_from('<Q', data, 40)
    size, count, names = struct.unpack_from('<HHH', data, 58)
    off, length = struct.unpack_from('<QQ', data, table + names*size + 24)
    strings = data[off:off+length]
    found = 0
    for index in range(count):
        entry = table + index*size
        name, kind = struct.unpack_from('<II', data, entry)
        if kind != 7 or strings[name:name+19] != b'.note.gnu.build-id\0':
            continue
        pos, length = struct.unpack_from('<QQ', data, entry+24)
        if length != 36 or data[pos:pos+16] != struct.pack('<III4s', 4, 20, 3, b'GNU\0'):
            raise ValueError(f'Unexpected build ID: {path}')
        data[pos+16:pos+36] = bytes(20)
        found += 1
    if found != 1:
        raise ValueError(f'Missing or duplicate build ID: {path}')
    return hashlib.sha256(data).digest()


def fingerprint(root):
    state = hashlib.sha256()
    paths = sorted((root/'kernel').rglob('*.ko.zst'))
    if len(paths) != 956:
        raise ValueError(f'Expected 956 base modules, got {len(paths)}')
    for path in paths + sorted(root.glob('modules.*')):
        if path.is_symlink() or not path.is_file():
            raise ValueError(path)
        state.update(str(path.relative_to(root)).encode() + b'\0')
        state.update(normalized(path) if path.suffix == '.zst' else hashlib.sha256(path.read_bytes()).digest())
    return state.hexdigest()


if __name__ == '__main__':
    print(fingerprint(Path(sys.argv[1])))
