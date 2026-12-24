"""Android boot v4 with an embedded initramfs, followed by a private EROFS."""
from pathlib import Path
import hashlib
import struct

PAGE = 4096
BASE_SHA256 = '543d078a7019bf691164026b2c8f6bf5e04fd56192dc19cc0e1638b3553e40ab'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def header(base):
    if digest(base) != BASE_SHA256:
        raise ValueError('unexpected boot template')
    with base.open('rb') as stream:
        page = stream.read(PAGE)
    if (page[:8] != b'ANDROID!' or struct.unpack_from('<I',page,40)[0] != 4 or
            struct.unpack_from('<I',page,12)[0] or struct.unpack_from('<I',page,1580)[0]):
        raise ValueError('requires boot v4 without external ramdisk or boot signature')
    return bytearray(page)


def tail_offset(page):
    size, = struct.unpack_from('<I',page,8)
    return PAGE + ((size + PAGE - 1) // PAGE) * PAGE


def make_prefix(base, kernel=None):
    page = header(base)
    if kernel is None:
        with base.open('rb') as stream:
            return stream.read(tail_offset(page))
    data = kernel.read_bytes()
    if data[56:60] != b'ARM\x64':
        raise ValueError('expected uncompressed ARM64 Image')
    struct.pack_into('<I',page,8,len(data))
    return bytes(page) + data + bytes(-len(data) % PAGE)


def validate(image, base, expected):
    if image.stat().st_size != base.stat().st_size:
        raise ValueError('boot partition size mismatch')
    with image.open('rb') as stream:
        if stream.read(len(expected)) != expected or tail_offset(expected) != len(expected):
            raise ValueError('boot prefix mismatch')
        stream.seek(len(expected)+1024)
        if stream.read(4) != bytes.fromhex('e2e1f5e0'):
            raise ValueError('missing EROFS superblock')
