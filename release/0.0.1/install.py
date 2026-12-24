#!/usr/bin/env python3
"""Arch Linux ARM + Plasma Mobile 0.0.1 fresh install for the 512 GB XQ-DQ72.

USB checks and rescue protocol adapted from takanashi-tetsuya/denial-pdx234,
full/install.py. Never write userdata from Sony Fastboot.
"""
import argparse
import getpass
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess as sp
import sys
import tempfile
import time

BASE = Path(__file__).resolve().parent
LOCK = '205e7b632492336033be4f4569bbcd2a43cc7a1851a053c8bee7eb08e719811f'
RESCUE = '7.3.7-pdx234-p0'
PHRASE = 'ERASE XQ-DQ72 USERDATA'
ARCHIVE = 'arch-pdx234-0.0.1-userdata.img.gz'
URL = 'https://github.com/takanashi-tetsuya/sony-xperia-1-v-archlinux-kde/releases/download/0.0.1/'
GZ_HASH = 'dc459ab776567dd60d62e67145a99bfbddc5a4d9bf862f70ad293c5bfdc4c60a'
SPARSE_HASH = 'e635b67156a0b47f04c4e4e1800a8e63d68b34d1d951e9b3c5b0ff66fe00aec3'
PLACEHOLDER = b'PDX234-0.0.1-CREDENTIAL'.ljust(106,b'_')
OFFSET = 5025928


def must(ok, why):
    if not ok:
        raise SystemExit(why)


def log(msg):
    print(time.strftime('%H:%M:%S'), msg, flush=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    must(path.is_file() and not path.is_symlink(), 'Missing or linked file '+path.name)
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def archive_parts(folder, auto):
    listing = BASE/'parts.sha256'
    must(digest(listing)=='a229bdd13d30b246ba8b166a3a1cc7ce817c46c41478541a53df0994de1a0ab2',
         'Wrong distribution volume list')
    lines = listing.read_text().splitlines()
    for i,line in enumerate(lines):
        checksum, name = line.split()
        must(name==ARCHIVE+f'.part{i:02d}','Bad part number')
        path = BASE/name
        if not path.exists():
            path = BASE.parent/name
        if not path.exists() and auto:
            log(f'Downloading Arch system {i+1}/{len(lines)}')
            path = folder/name
            sp.run(['curl','-fsSL','--proto','=https','--proto-redir','=https','--retry','3',
                    '--connect-timeout','30','--output',path,URL+name],check=True)
        must(digest(path)==checksum,'Wrong part '+name)
        yield path


def payload(folder, auto):
    path = BASE/ARCHIVE
    if not path.exists():
        path = BASE.parent/ARCHIVE
    if not path.exists():
        path = folder/ARCHIVE
        with path.open('xb') as out:
            for part in archive_parts(folder,auto):
                with part.open('rb') as src:
                    shutil.copyfileobj(src,out,1024*1024)
                if part.parent==folder:
                    part.unlink()
    must(digest(path)==GZ_HASH,'Incorrect Arch payload')
    target = folder/'userdata.img'
    with gzip.open(path,'rb') as src, target.open('xb') as out:
        shutil.copyfileobj(src,out,1024*1024)
    must(digest(target)==SPARSE_HASH,'Corrupt sparse image')
    with target.open('rb') as f:
        f.seek(OFFSET)
        must(f.read(107)==PLACEHOLDER+b'\n','Credential slot mismatch')
    return target


def manifest():
    p = BASE/'images.json'
    must(digest(p)==LOCK,'Wrong image metadata')
    m = json.loads(p.read_text())
    for name in ('installer','boot'):
        must(digest(BASE/(name+'.template')) == m[name]['blank'],'Invalid '+name+' template')
    return m


def tlv(tag, data):
    return struct.pack('<II',tag,len(data))+data+bytes(-len(data)%4)


def firmware(m, read):
    blobs = {}
    for name,(expected,size) in m['inputs'].items():
        data = read(name)
        must(len(data)==size and sha(data)==expected,
             'Missing or different /vendor/'+name+'. Stopped before writing. Use matching stock Android.')
        blobs[name] = data
    ident = tlv(0,b'bus=pci,vendor=17cb,device=1107,subsystem-vendor=17cb,'
                  b'subsystem-device=1107,qmi-chip-id=2,qmi-board-id=49')
    blobs['board'] = (b'QCA-ATH12K-BOARD'.ljust(20,b'\0')
                      +tlv(0,ident+tlv(1,blobs['etc/wifi/bdwlan.e31']))
                      +tlv(1,ident+tlv(1,blobs['etc/wifi/regdb.bin'])))
    return blobs


def assemble(m, blobs, folder):
    for name in ('installer','boot'):
        spec = m[name]
        raw = bytearray((BASE/(name+'.template')).read_bytes())
        for key,pos,n in spec['slots']:
            must(0 <= pos <= len(raw)-n and len(blobs[key])==n and not any(raw[pos:pos+n]),
                 'Invalid firmware slot')
            raw[pos:pos+n] = blobs[key]
        must(len(raw)==100663296 and sha(raw)==spec['sha256'],'Unexpected '+name+' image')
        (folder/(name+'.img')).write_bytes(raw)
    log('Verified all nine stock files and both complete boot images locally.')


def set_credential(path):
    must(sys.stdin.isatty(),'Use an interactive terminal.')
    pin = getpass.getpass('New KDE login PIN (8 to 32 digits, hidden): ')
    must(re.fullmatch('[0-9]{8,32}',pin) and getpass.getpass('Repeat PIN: ')==pin,'Invalid PIN or mismatch')
    hashed = sp.check_output(['openssl','passwd','-6','-stdin'],input=pin.encode()+b'\n').strip()
    must(re.fullmatch(rb'\$6\$[a-zA-Z0-9./]{16}\$[a-zA-Z0-9./]{86}',hashed),'Unsupported OpenSSL')
    with path.open('r+b') as f:
        f.seek(OFFSET)
        must(f.read(len(PLACEHOLDER))==PLACEHOLDER,'Incorrect sparse template')
        f.seek(OFFSET)
        f.write(hashed)
    with path.open('rb') as f:
        h = hashlib.sha256(f.read(OFFSET))
        must(f.read(len(hashed))==hashed,'Local write failed')
        h.update(PLACEHOLDER)
        for data in iter(lambda:f.read(1024*1024),b''):
            h.update(data)
        must(h.hexdigest()==SPARSE_HASH,'Arch payload changed')
    return digest(path)


def run(*args, timeout=15):
    try:
        result = sp.run(args, text=True, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=timeout)
    except (sp.TimeoutExpired, OSError):
        raise SystemExit('Tool unavailable or timed out. Check phone before proceeding.')
    if result.returncode or 'FAILED' in result.stdout:
        # Do not print device identifiers or full ADB output.
        raise SystemExit('Tool failed during '+str(args[3] if len(args)>3 else args[1])+'. No automatic retry.')
    return result.stdout.strip()


class Installer:
    def __init__(self, adb, fastboot):
        self.adb, self.fb = adb, fastboot

    def android(self):
        devices = run(self.adb,'devices').splitlines()
        rows = [l.split() for l in devices if l.strip() and not l.startswith(('List of devices','*'))]
        must(len(rows)==1 and len(rows[0])==2 and rows[0][1]=='device', 'Connect just one authorized Android via USB.')
        self.serial = rows[0][0]
        must(re.fullmatch(r'[A-Za-z0-9_-]+',self.serial) and run(self.adb,'-d','get-serialno')==self.serial, 'USB only')
        self.port = run(self.adb,'-d','get-devpath')
        must(re.fullmatch(r'usb:\d+-[\d.]+',self.port), 'Need a Linux USB connection')
        def shell(*a):
            return run(self.adb,'-s',self.serial,'shell','-T',*a)
        for key, value in [('ro.product.model','XQ-DQ72'),('ro.boot.slot_suffix','_a'),
                           ('ro.build.display.id','67.2.A.3.178 release-keys'),('ro.build.version.release','15'),
                           ('ro.boot.verifiedbootstate','orange'),('ro.boot.flash.locked','0'),('sys.boot_completed','1')]:
            must(shell('getprop',key)==value, 'Unexpected Android property '+key)
        bat = dict(re.findall(r'^\s*(level|temperature|health): (-?\d+)\s*$',shell('dumpsys','battery'),re.M))
        must(bat.get('health')=='2' and 45<=int(bat.get('level','0'))<=100 and 100<=int(bat.get('temperature','0'))<400,
             'Check battery level, temperature or health')
        must(not run(self.fb,'devices'), 'Disconnect other Fastboot devices')
        log('Sony Android 15 A, XQ-DQ72 67.2.A.3.178 unlocked. Battery '+bat['level']+'%.')

    def wait(self, ident, timeout):
        end = time.monotonic()+timeout
        while time.monotonic()<end:
            rows = run(self.fb,'devices','-l').splitlines()
            if rows:
                parts = rows[0].split()
                must(len(rows)==1 and parts[:2]==[ident,'fastboot'] and self.port in parts[2:],
                     'Wrong phone, USB port or Fastboot mode. Stopped.')
                self.ident = ident
                return
            time.sleep(1)
        raise SystemExit('Fastboot did not appear. Inspect the phone, do not restart the installation blindly.')

    def cmd(self,*args,timeout=15):
        return run(self.fb,'-s',self.ident,*args,timeout=timeout)

    def var(self,key):
        data = self.cmd('getvar',key)
        values = re.findall(r'^(?:\(bootloader\) )?'+re.escape(key)+r':[ \t]*([^\r\n]+)$',data,re.M)
        must(len(values)==1,'Unsupported variable '+key)
        return values[0].strip()

    def bootloader(self,slot,timeout=150):
        self.wait(self.serial,timeout)
        must(self.var('unlocked')=='yes' and self.var('slot-successful:a')=='yes' and self.var('current-slot')==slot,
             'Unexpected bootloader or slot state')
        must(int(self.var('partition-size:boot_b'),0)==100663296 and int(self.var('partition-size:userdata'),0)==0x717daa5000,
             'Wrong partition layout')
        log('Checked hardware Fastboot, slot '+slot+', A successful, 512 GB layout.')

    def rescue(self):
        self.wait(RESCUE,180)
        must(self.var('product')=='Sony Xperia 1 V' and self.var('denial-install')=='yes' and
             self.var('current-slot')=='b' and self.var('partition-type:userdata')=='raw' and
             int(self.var('partition-size:userdata'),0)==0x717daa5000 and
             int(self.var('max-download-size'),0)==1<<30, 'Unexpected rescue Fastboot')
        log('Confirmed USB installer on B. Writing shared userdata now. Keep USB connected.')

    def read(self, name):
        p = sp.run([self.adb,'-s',self.serial,'exec-out','cat','/vendor/'+name],
                   stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=45)
        must(not p.returncode,'Cannot read stock file '+name)
        return p.stdout

    def boot(self, folder, name, m):
        must(self.ident==self.serial and name in ('installer','boot'),'Invalid boot target')
        img = folder/(name+'.img')
        must(digest(img)==m[name]['sha256'],'Boot image changed')
        log('Writing boot_b ('+name+')')
        self.cmd('flash','boot_b',img,timeout=150)
        if name=='installer':
            self.cmd('set_active','b')
        must(self.var('current-slot')=='b','B not selected')
        self.cmd('reboot')

    def install(self, folder, m):
        data = folder/'userdata.img'
        expected = set_credential(data)
        print('WARNING: BOTH slots share userdata. ALL apps, accounts, photos and other files will be lost.')
        print('Replaces boot_b. No backup. Only for 512 GB XQ-DQ72 TW 67.2.A.3.178 with compatible B boot chain.')
        print('Make sure no OTA or snapshot merge is in progress. This experimental system has NO calls or emergency service.')
        must(input('Type '+PHRASE+' to proceed: ')==PHRASE,'Cancelled')
        original = (self.serial,self.port)
        self.android()
        must(original==(self.serial,self.port),'Device changed')
        run(self.adb,'-s',self.serial,'reboot','bootloader')
        self.bootloader('a')
        self.boot(folder,'installer',m)
        self.rescue()
        must(digest(data)==expected,'System image changed')
        result = self.cmd('flash','userdata',data,timeout=1800)
        must(re.search(r"Writing 'userdata'\s+OKAY",result),'No userdata acknowledgement. Inspect device.')
        self.cmd('reboot','bootloader')
        self.bootloader('b')
        self.boot(folder,'boot',m)
        log('Transfer finished. The phone still needs to install packages. Wait for Plasma Login.')
        log('Use your new PIN. Verify the desktop and the B slot before restarting.')


def main():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--check',action='store_true',help='read stock files and verify both images without flashing')
    mode.add_argument('--install',action='store_true',help='interactive fresh installation, erases shared userdata')
    p.add_argument('--download',action='store_true',help='fetch the system archive if missing')
    p.add_argument('--adb',default='adb')
    p.add_argument('--fastboot',default='fastboot')
    a=p.parse_args()
    must(sys.platform=='linux' and sys.version_info >= (3,11),'Linux and Python 3.11+ required')
    os.umask(0o077)
    m=manifest()
    with tempfile.TemporaryDirectory(prefix='.pdx234-',dir=BASE) as tmp:
        folder=Path(tmp)
        must(shutil.disk_usage(tmp).free>=2500000000,'Need 2.5 GB free in installer directory')
        payload(folder,a.download)
        log('Offline checks passed. No USB writes.')
        if a.check or a.install:
            phone=Installer(a.adb,a.fastboot)
            phone.android()
            assemble(m,firmware(m,phone.read),folder)
            if a.install:
                phone.install(folder,m)
            else:
                log('Read-only check complete. No reboot. Fastboot partition checks run during install.')


if __name__=='__main__':
    try:
        main()
    except (OSError,sp.SubprocessError,EOFError,KeyboardInterrupt) as exc:
        raise SystemExit('Stopped ('+type(exc).__name__+'). Check the last step before retrying.') from None
