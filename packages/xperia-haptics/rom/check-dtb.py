# SPDX-License-Identifier: MIT
"""Verify the selected CS40 haptic node in the actual built-in DTB."""
from pathlib import Path
import re
import subprocess
import sys


def validate(data, mode):
    node, = re.findall(r'\bhaptic-driver@40\s*\{([^{}]*)\};', data)
    if 'compatible = "cirrus,cs40l25a";' not in node:
        raise ValueError('controller compatible')
    reset, = re.findall(r'reset-gpios = <([^>]*)>;', node)
    tlmm, line, polarity = map(lambda v: int(v, 0), reset.split())
    if (line, polarity) != (66, 1):
        raise ValueError('reset polarity or location')
    if mode == 'rom':
        trigger, = re.findall(r'trigger-gpios = <([^>]*)>;', node)
        if [int(v, 0) for v in trigger.split()] != [tlmm, 128, 0]:
            raise ValueError('trigger polarity or location')
        if 'firmware-name' in node:
            raise ValueError('unnecessary firmware reference')
    elif mode != 'prince' or 'firmware-name = "cs40l25a_a2h.wmfw";' not in node:
        raise ValueError('unexpected mode or firmware')


if __name__ == '__main__':
    path, kernel, mode = sys.argv[1:]
    dtb = Path(path).read_bytes()
    image = Path(kernel).read_bytes()
    if image.count(dtb) != 1:
        raise ValueError('missing or duplicated built-in DTB')
    if mode == 'rom' and any(name in image for name in
                             (b'cs40l25a_a2h.wmfw', b'cs40l25a_a2h.bin', b'cs40l20.bin')):
        raise ValueError('legacy haptics name in kernel')
    validate(subprocess.check_output(['dtc', '-q', '-I', 'dtb', '-O', 'dts', path],
                                     text=True), mode)
    print('Built-in CS40L25A DT verified for', mode)
