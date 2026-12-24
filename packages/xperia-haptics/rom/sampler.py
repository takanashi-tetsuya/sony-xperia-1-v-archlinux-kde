# SPDX-License-Identifier: GPL-2.0-only
"""Private accelerometer test copy only. Leave the system's libssc untouched."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

# SSCSensor in the ARM package 0.4.4-1 selects the first positive rate.
# Its sample-rate property is read-only. Select the first advertised rate
# >= 400 Hz in the measuring process only. Never invent an unsupported rate.
# Preserve the attribute presence check, empty list check and no-rate exit.
asm = """
.text
    mov w0, #0x43c80000
    fmov s31, w0
next:
    ldr x1, [x11], #8
    ldr w2, [x1, #40]
    cbz w2, skip
    ldr s30, [x1, #44]
    fcmpe s30, s31
    b.ge . + (0xb704 - 0xb380)
skip:
    subs x4, x4, #1
    b.ne next
    b . - (0xb38c - 0xb200)
"""
pkg, dest = map(Path, sys.argv[1:])
src = bytearray(subprocess.check_output(['tar', '-xOf', pkg, 'usr/lib/libssc.so.2']))
if hashlib.sha256(src).hexdigest() != '8f5961a350d04cb12e235e8d86d6ab8ca65784b2bae562e072de0b730ecc7f23':
    sys.exit('unknown diagnostic libssc')
with tempfile.TemporaryDirectory() as tmp:
    obj = Path(tmp)/'sampler.o'
    block = Path(tmp)/'sampler.bin'
    subprocess.run(['aarch64-linux-gnu-as','-o',obj,'-'], input=asm.encode(), check=True)
    subprocess.run(['aarch64-linux-gnu-objcopy','-O','binary','-j','.text',obj,block], check=True)
    code = block.read_bytes()
if len(code) != 44 or struct.unpack_from('<I', code, 40)[0] != 0x17ffff9d:
    sys.exit('bad sampler layout')
src[0xb364:0xb390] = code
dest.write_bytes(src)
