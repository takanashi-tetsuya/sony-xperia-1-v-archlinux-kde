"""Recompile the MM call controller against the locked KDE tree and link an isolated daemon."""
from pathlib import Path
import os
import shlex
import subprocess
import sys
import tempfile

root = Path(os.environ['X'])
obj = root / 'build/mm/obj'
source = root / 'build/plasma-dialer/modem-daemon/src/mm-modem-controller.cpp'
header = Path(__file__).with_name('status.h').resolve()


def patch(text):
    prefix, method = text.split('void ModemManagerController::sendDtmf(')
    body, suffix = method.split('\n}',1)
    for pattern, label in [('deviceUni not found:', 'no-device'), ('voiceInterface not found','no-voice'),
                           ('call not found', 'no-call')]:
        lines = body.splitlines()
        index, = [i for i,line in enumerate(lines) if pattern in line]
        lines[index] = f'        dtmfReport("{label}");'
        body = '\n'.join(lines)
    before, after = body.split('    call->sendDtmf(safeTones);')
    return (prefix + '#include "status.h"\n\nvoid ModemManagerController::sendDtmf(' + before
            + '    observeDtmf(this, call->sendDtmf(safeTones));' + after + '\n}' + suffix)


def main(dest):
    if not dest.is_absolute() or dest.exists():
        raise ValueError('expected a new absolute output path')
    lines = subprocess.check_output(['ninja','-t','commands','modem-daemon'],cwd=obj,text=True)
    commands = [shlex.split(line) for line in lines.splitlines()]
    compiler, = [cmd for cmd in commands if cmd[-2:]==['-o','mm-modem-controller.o']]
    linker, = [cmd for cmd in commands if '-o' in cmd and cmd[cmd.index('-o')+1]=='modem-daemon']
    if Path(compiler[0]).name != 'aarch64-linux-gnu-g++-15' or compiler[0]!=linker[0]:
        raise ValueError('unexpected toolchain')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        work = Path(tmp)
        changed = work/source.name
        changed.write_text(patch(source.read_text()))
        new_obj = work/'mm-modem-controller.o'
        compiler[compiler.index(str(source))] = str(changed)
        compiler[-1] = str(new_obj)
        compiler[compiler.index('-MF')+1] = str(work/'deps')
        compiler.extend(['-I'+str(header.parent),'-I'+str(source.parent)])
        subprocess.run(compiler,check=True,cwd=obj)
        linker[linker.index('mm-modem-controller.o')] = str(new_obj)
        linker[linker.index('-o')+1] = str(work/'modem-daemon')
        subprocess.run(linker,check=True,cwd=obj)
        subprocess.run(['aarch64-linux-gnu-strip','--strip-unneeded','-o',str(dest),
                        str(work/'modem-daemon')],check=True)
        dest.chmod(0o755)
        if b'XperiaKeypad' not in dest.read_bytes():
            raise ValueError('missing keypad diagnostics')


if __name__=='__main__':
    main(Path(sys.argv[1]))
