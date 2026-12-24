"""Generate a fresh reproducible newc archive. Never unpack the original init."""
import io
from pathlib import Path
import subprocess
import sys

src = Path(__file__).resolve().parent
template = (src / 'init.in').read_text()
if template.count('@ENTER_ROOT@') != 1:
    raise ValueError('missing or ambiguous root stage')
init = template.replace('@ENTER_ROOT@', (src.parent / 'enter-root').read_text().rstrip())
subprocess.run(['busybox', 'sh', '-n'], input=init.encode(), check=True)
archive = io.BytesIO()

def entry(name, mode, data=b''):
    offset = archive.tell()
    fields = [offset // 4 + 1, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name)+1, 0]
    archive.write(b'070701' + ''.join(f'{x:08x}' for x in fields).encode())
    archive.write(name.encode() + b'\0')
    archive.write(bytes(-archive.tell() % 4))
    archive.write(data)
    archive.write(bytes(-archive.tell() % 4))

for directory in ('bin','dev','etc','newroot','proc','run','sys','tmp'):
    entry(directory, 0o40755)
for name in ('bin/busybox', 'bin/fastboot', 'bin/key-held'):
    with open(sys.argv[1], 'rb') as stream:
        data = subprocess.check_output(['cpio','--quiet','-i','--to-stdout',name], stdin=stream)
    if data[:4] != b'\x7fELF' or data[18:20] != b'\xb7\0':
        raise ValueError(name)
    entry(name, 0o100755, data)
entry('init', 0o100755, init.encode())
entry('TRAILER!!!', 0)
archive.write(bytes(-archive.tell() % 512))
Path(sys.argv[2]).write_bytes(archive.getvalue())
