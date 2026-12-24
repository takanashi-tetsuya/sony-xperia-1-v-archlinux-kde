"""Maintainer build from an offline, known kernel and a stock file fixture."""
from pathlib import Path
import hashlib
import json
import shutil
import struct
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = ROOT/'src'
REL = '7.3.7-pdx234-p0'
SIZE = 100663296


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition):
    if not condition:
        raise ValueError('unexpected input')


def initrd(cpio, mode):
    data = bytearray()

    def entry(name, perms, content=b''):
        fields = [len(data)//4 + 1, perms, 0, 0, 1, 0, len(content), 0, 0, 0, 0, len(name)+1, 0]
        data.extend(b'070701' + ''.join(f'{n:08x}' for n in fields).encode())
        data.extend(name.encode()+b'\0')
        data.extend(bytes(-len(data) % 4))
        data.extend(content)
        data.extend(bytes(-len(data) % 4))

    for d in 'bin dev etc newroot proc run sys tmp'.split():
        entry(d, 0o40755)
    bins = ['bin/busybox']
    if mode == 'installer':
        bins.append('bin/fastboot')
        script = (SRC/'boot/init.in').read_text().split('@ENTER_ROOT@')[0]
        script += '\nrescue "Arch Linux ARM 0.0.1 - use the installer on your computer"\n'
    else:
        script = (HERE/'init').read_text()
        script = script.replace('@PROVISION@', sha((HERE/'provision').read_bytes()))
        script = script.replace('@MANIFEST@', sha((HERE/'packages.sha256').read_bytes()))
    sp.run(['busybox','sh','-n'], input=script.encode(), check=True)
    for name in bins:
        entry(name, 0o100755, sp.check_output(['cpio','--quiet','-i','--to-stdout',name],input=cpio))
    entry('init', 0o100755,script.encode())
    entry('TRAILER!!!', 0)
    require(len(data) <= len(cpio))
    return data.ljust(len(cpio), b'\0')


def support(old, fw, tmp):
    base = tmp/'lib/modules'
    tree = base/REL

    def add(source, dest):
        target = tree/dest
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,target)
        target.chmod(0o755 if source.stat().st_mode & 0o111 else 0o644)

    def enable(unit, target, kind='system'):
        p = tree/'systemd'/kind/(target+'.target.wants')/unit
        p.parent.mkdir(parents=True,exist_ok=True)
        p.symlink_to('../'+unit)

    exclude = ['imx563','imx650','imx663','imx888','snd-soc-cs35l45','snd-soc-cs35l45-i2c']
    for p in (old/'kernel').rglob('*.ko.zst'):
        if p.name.removesuffix('.ko.zst') not in exclude:
            add(p,p.relative_to(old))
    for name in ['modules.builtin','modules.builtin.modinfo','modules.order']:
        add(old/name,name)
    order = tree/'modules.order'
    order.write_text(''.join(line for line in order.read_text().splitlines(True)
                             if (tree/(line.strip()+'.zst')).is_file()))
    sp.run(['depmod','-b',tmp,REL],check=True)
    require('sw82907.ko' in (tree/'modules.dep').read_text())
    for name in ['qbootctl','qbootctl.LICENSE','qbootctl.build','85-phone-radio-addr.rules']:
        add(old/'platform'/name,'platform/'+name)
    require(sha((tree/'platform/qbootctl').read_bytes())=='61e6b1dd11bc646bf52c0456bcd9590cbc4524d7188c99b698189f6178f1baf0')
    for name in ['radio.py','clock.py','slot.py']:
        add(SRC/'platform'/name,'platform/'+name)
    for name in ['pdx234-clock-save.service','pdx234-clock-save.path','pdx234-clock.service',
                 'pdx234-bt@.service','slot-success.service']:
        add(SRC/'platform'/name,'systemd/system/'+name)
    for name in ['scale','select-output']:
        add(SRC/'session'/name,'libexec/'+name)
    add(SRC/'session/pdx234-display.service','systemd/system/pdx234-display.service')
    add(SRC/'wlan/login-compositor','libexec/login-compositor')
    (tree/'libexec/login-compositor').chmod(0o755)
    add(SRC/'wlan/kscreenlockerrc','login-policy/kscreenlockerrc')
    for name in ['plasma-login-kwin_wayland','plasma-kwin_wayland']:
        add(SRC/'wlan/login-kwin.conf',f'systemd/user/{name}.service.d/80-pdx234.conf')
    add(SRC/'wlan/login-compositor.conf','systemd/user/plasma-kwin_wayland.service.d/85-login.conf')
    add(old/'systemd/user/xperia-scale.service','systemd/user/xperia-scale.service')
    for p in (old/'plasma-data/kwin/effects/mobiletaskswitcher').rglob('*'):
        if p.suffix in {'.qml','.json'}:
            add(p,p.relative_to(old))
    add(HERE/'pdx234-session.service','systemd/system/pdx234-session.service')
    add(HERE/'arch-keys.service','systemd/system/arch-keys.service')
    enable('xperia-scale.service','graphical-session','user')
    enable('pdx234-clock.service','sysinit')
    enable('pdx234-clock-save.path','paths')
    for name in ['pdx234-session.service','slot-success.service','arch-keys.service']:
        enable(name,'multi-user')
    (tree/'firmware/qcom/sm8550/Sony/yodo').mkdir(parents=True)
    for p in fw.rglob('*'):
        if p.is_file() and p.relative_to(fw).parts[0] in ('ath12k','qca'):
            add(p,'firmware/'+str(p.relative_to(fw)))
    dest = tmp/'support.erofs'
    sp.run(['mkfs.erofs','-E','noinline_data','--all-root','-T1',
            '-Uf902019a-51fa-4e59-84fa-425c23568ad1',dest,base],check=True,stdout=sp.DEVNULL)
    sp.run(['fsck.erofs','--extract='+str(tmp/'inspect'),dest],check=True)
    sp.run(['diff','--no-dereference','-qr',base,tmp/'inspect'],check=True)
    return dest.read_bytes()


def build(lab, vendor, fw, out):
    out.mkdir(exist_ok=True)
    clean = lab/'clean166'
    prefix = (clean/'prefix').read_bytes()
    cpio = (lab/'boot-kernel/init.cpio').read_bytes()
    require(sha(prefix) == '1bf7a0ebddd65057d03c0fd809619cdf09a4137dfb616731b61a2819fd2f9c09')
    require(sha(cpio) == '36a72032ea8bfd57d92e7a072f1cfee91d2b5d9d598100db846b8558dcea1784')
    require(prefix.count(cpio)==1)
    blobs = {}
    inputs = {}
    for line in (ROOT/'firmware/vendor.sha256').read_text().splitlines():
        digest, name = line.split()
        if 'cs35' in name or 'egisap' in name or 'vpu30' in name:
            continue
        blob = (vendor/name).read_bytes()
        require(sha(blob)==digest)
        inputs[name] = [digest,len(blob)]
        if name != 'etc/wifi/bdwlan.e31':
            blobs[name]=blob
    board = 'ath12k/WCN7850/hw2.0/board-2.bin'
    blobs['board']=(fw/board).read_bytes()
    require(sha(blobs['board'])=='a84b8fa4c7fd4b0847c0f804aae6c8ea82a55e17977b143ab03e40b70f7aecdc')
    manifest={'inputs':inputs}
    with tempfile.TemporaryDirectory() as work:
        tmp=Path(work)
        erofs=support(clean/'tree'/REL,fw,tmp)
        for mode in ['installer','boot']:
            image=tmp/'boot.img'
            image.write_bytes(prefix.replace(cpio,initrd(cpio,mode))+(erofs if mode=='boot' else b''))
            sp.run(['avbtool','add_hash_footer','--image',image,'--partition_size',str(SIZE),
                    '--partition_name','boot','--algorithm','NONE','--hash_algorithm','sha256',
                    '--salt',sha(mode.encode()),'--rollback_index','1780272000'],check=True)
            sp.run(['avbtool','verify_image','--image',image],check=True)
            orig=image.read_bytes()
            raw=bytearray(orig)
            slots=[]
            # Remove the board container before its nested regulatory input.
            for key,blob in sorted(blobs.items(),key=lambda x:-len(x[1])):
                if mode=='installer' and not key.startswith('firmware/'):
                    continue
                if raw.count(blob)!=1:
                    raise ValueError((key,raw.count(blob)))
                off=raw.index(blob)
                slots.append([key,off,len(blob)])
                raw[off:off+len(blob)]=bytes(len(blob))
            for p in vendor.rglob('*'):
                if p.is_file() and p.stat().st_size>=256 and p.read_bytes() in raw:
                    raise ValueError(p.name)
            require(len(raw)==SIZE)
            (out/(mode+'.template')).write_bytes(raw)
            manifest[mode]={'sha256':sha(orig),'blank':sha(raw),'slots':slots}
    (out/'images.json').write_text(json.dumps(manifest,indent=2)+'\n')


if __name__=='__main__':
    build(*(Path(s).resolve() for s in sys.argv[1:]))
