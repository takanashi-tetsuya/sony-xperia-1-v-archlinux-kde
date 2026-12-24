# SPDX-License-Identifier: GPL-2.0-only
"""Run the actual driver control path against a virtual clock and faulting bus."""
from pathlib import Path
import subprocess
import tempfile

here = Path(__file__).resolve().parent
driver = (here/'cs40l25.c').read_text()
sections = [
    ('struct haptic {', '/* Verify both'),
    ('static int expect(', 'static void shutdown_rom('),
]
with tempfile.TemporaryDirectory() as tmp:
    mock = (here/'mock.c').read_text()
    source = Path(tmp)/'test.c'
    body = '\n'.join(driver[driver.index(a):driver.index(b)] for a, b in sections)
    source.write_text(mock.replace('/* driver */', body))
    exe = Path(tmp)/'test'
    subprocess.run(['cc','-I',here,'-O2','-Wall','-Werror','-Wno-unused-function',
                    '-fsanitize=undefined','-fno-sanitize-recover=all',source,'-o',exe], check=True)
    subprocess.run([exe], check=True)
