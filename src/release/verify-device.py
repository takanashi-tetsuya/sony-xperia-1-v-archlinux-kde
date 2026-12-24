"""Verify an isolated Xperia root plan before packaging, without installing it."""
import hashlib
import sys
import tarfile
from pathlib import Path

RELEASE = Path(__file__).resolve().parent
ROOT = RELEASE.parents[1]
BUILD = ROOT / 'build'
DEVICE = ROOT / 'packages/device-sony-pdx234'
RETIRED = {'dmail', 'hapticd', 'steinerd', 'braun', 'alsa-ucm-phonewave',
           'slot-success', 'rtc-offset', 'ufs-boot-lpm', 'zram-swap', 'radio-addr', 'rfsd', 'hexagonrpcd',
           'fastrpc-audio', 'fingerprint-phonewave', 'libfprint-phonewave', 'qcom-keymint'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def versions(path):
    lines = path.read_text().splitlines()
    result = dict(line.split() for line in lines)
    require(len(lines) == len(result), f'duplicate package in {path}')
    return result


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check_config(payload, local):
    with tarfile.open(payload / local['device-sony-pdx234']) as package:
        files = {f.name for f in package if not f.isdir() and not f.name.startswith('.')}
        expected = {
            'usr/lib/systemd/network/10-phone-usb.link',
            'usr/lib/systemd/network/10-phone-usb.network',
            'usr/lib/NetworkManager/conf.d/70-phone-usb.conf',
            'usr/lib/NetworkManager/conf.d/70-phone-dns.conf',
            'usr/lib/udev/rules.d/70-xperia.rules',
            'usr/lib/udev/hwdb.d/61-pdx234-battery.hwdb',
            'usr/lib/systemd/sleep.conf.d/70-phone-sleep.conf',
            'usr/lib/tmpfiles.d/pdx234-msm.conf',
            'usr/lib/sysusers.d/pdx234-gatekeeper.conf',
            'usr/share/licenses/device-sony-pdx234/LICENSE',
        }
        require(files == expected, 'unexpected device package layout')
        for name in files:
            item = package.getmember(name)
            require(item.isfile() and item.mode == 0o644 and item.uid == item.gid == 0, name)
            require(package.extractfile(item).read() == (DEVICE / Path(name).name).read_bytes(), name)

    with tarfile.open(payload / local['pdx234-hexagonrpc']) as rpc:
        source = ROOT / 'packages/pdx234-hexagonrpc'
        for item in ('usr/bin/hexagonrpcd', 'usr/lib/libhexagonrpc.so.0.5'):
            elf = rpc.extractfile(item).read(20)
            require(elf[:6] == b'\x7fELF\x02\x01' and elf[18:] == b'\xb7\0', item)
        for item in ('usr/lib/hexagonrpcd/stock-sensors', 'usr/lib/udev/rules.d/70-hexagonrpcd.rules',
                     'usr/lib/systemd/system/hexagonrpcd@.service',
                     'usr/lib/systemd/system/hexagonrpcd-stock-sensors@.service'):
            require(rpc.extractfile(item).read() == (source / Path(item).name).read_bytes(), item)
        require(not any('/phonewave/' in name or 'registry/' in name or name.endswith('.json')
                        for name in rpc.getnames()), 'unexpected DSP payload')
    with tarfile.open(payload / local['fprintd']) as auth:
        for path in ('usr/lib/fprintd', 'usr/lib/security/pam_fprintd.so'):
            require(auth.getmember(path).isfile(), path)
        unit = auth.extractfile('usr/lib/systemd/system/fprintd.service').read()
        require(b'ExecStart=/usr/lib/fprintd' in unit.splitlines(), 'fprintd mount target changed')
    for name, soname in [('libgusb', 'libgusb.so.2'), ('libfprint', 'libfprint-2.so.2')]:
        with tarfile.open(payload / local[name]) as lib:
            alias = lib.getmember('usr/lib/' + soname)
            require(alias.issym() and alias.linkname.startswith(soname + '.')
                    and '/' not in alias.linkname and lib.getmember('usr/lib/' + alias.linkname).isfile(),
                    soname)
    with tarfile.open(payload / local['pdx234-keymint']) as keymint:
        daemon = 'usr/lib/pdx234-keymint/qcom-keymintd'
        elf = keymint.extractfile(daemon).read(20)
        require(elf[:6] == b'\x7fELF\x02\x01' and elf[18:] == b'\xb7\0', daemon)
        require(keymint.getmember(daemon).mode == 0o755, daemon)
        for suffix in ('socket', 'service'):
            name = 'qcom-keymint.' + suffix
            unit = keymint.extractfile('usr/lib/systemd/system/' + name).read()
            require(unit == (ROOT / 'packages/pdx234-keymint' / name).read_bytes(), name)
            if suffix == 'socket':
                require({b'SocketUser=root', b'SocketGroup=root', b'SocketMode=0600',
                         b'ListenStream=/run/keymint/worker.sock'} <= set(unit.splitlines()), name)
        require(not any('phonewave' in name or '.wants/' in name or 'tail-units' in name
                        for name in keymint.getnames()), 'unexpected KeyMint activation')
    modem = ROOT / 'packages/pdx234-linux-msm'
    for name, paths in {
        'qrtr': ['usr/lib/libqrtr.so.1.2', 'usr/bin/qrtr-cfg', 'usr/bin/qrtr-lookup'],
        'rmtfs': ['usr/bin/rmtfs'], 'tqftpserv': ['usr/bin/tqftpserv']
    }.items():
        with tarfile.open(payload / local[name]) as pkg:
            for path in paths:
                elf = pkg.extractfile(path).read(20)
                require(elf[:6] == b'\x7fELF\x02\x01' and elf[18:] == b'\xb7\0', path)
            if name == 'qrtr':
                for suffix, target in [('', 'libqrtr.so.1'), ('.1', 'libqrtr.so.1.2')]:
                    link = pkg.getmember('usr/lib/libqrtr.so' + suffix)
                    require(link.issym() and link.linkname == target, name)
            else:
                units = [name] if name == 'rmtfs' else [name, 'tqftpserv-stock']
                for service in units:
                    path = 'usr/lib/systemd/system/' + service + '.service'
                    content = pkg.extractfile(path).read()
                    require(content == (modem / Path(path).name).read_bytes(), path)
                    if service == 'rmtfs':
                        require(b'ExecStart=/usr/bin/rmtfs -r -P' in content.splitlines(), path)
                if name == 'tqftpserv':
                    path = 'usr/lib/tqftpserv/tqftpserv-stock'
                    require(pkg.extractfile(path).read() == (modem / 'tqftpserv-stock').read_bytes(), path)
    with tarfile.open(payload / 'overlay.tar') as overlay:
        entries = {f.name.removeprefix('./'): f for f in overlay if not f.isdir()}
        require(not files.intersection(entries), 'overlay replaces packaged configuration')
        for path, item in entries.items():
            require(not any(f'{pkg}.service' in path + item.linkname for pkg in RETIRED), path)
            require('radio-addr' not in path + item.linkname and 'rfsd@' not in path + item.linkname, path)
            require('xperia-video' not in path and 'XperiaVideo.desktop' not in path, path)
        for unit in ('rmtfs.service', 'tqftpserv.service'):
            link = entries['etc/systemd/system/multi-user.target.wants/' + unit]
            require(link.issym() and link.linkname == '/usr/lib/systemd/system/' + unit, unit)
        storage = 'goodix-secure-storage.service'
        link = entries['etc/systemd/system/multi-user.target.wants/' + storage]
        require(link.issym() and link.linkname == '/run/systemd/system/' + storage, storage)
        for app in ('Android', 'SonyUSB'):
            require(entries[f'usr/local/share/applications/org.xperia.{app}.desktop'].isfile(), app)
        viewer = ROOT / 'packages/xperia-sony-usb'
        app = 'usr/local/lib/xperia/sony-usb/'
        for file in ('viewfinder.py', 'uvc_monitor.py'):
            require(overlay.extractfile(entries[app + file]).read() == (viewer / file).read_bytes(), file)
        binary = entries[app + 'uvc-view']
        require(binary.isfile() and binary.mode == 0o755, binary.name)
        header = overlay.extractfile(binary).read(20)
        require(header[:6] == b'\x7fELF\x02\x01' and header[18:] == b'\xb7\0', binary.name)
        license_file = entries['usr/local/share/licenses/sony-usb/LICENSE']
        require(overlay.extractfile(license_file).read() == (viewer / 'LICENSE').read_bytes(), 'viewer license')
        ucm = 'usr/share/alsa/ucm2/'
        boot = '/usr/lib/modules/7.3.7-pdx234-p0/pdx234-ucm'
        for name, suffix in [('Qualcomm/sm8550/Xperia-PDX234', ''),
                             ('conf.d/sm8550/Xperia-PDX234.conf', '/Xperia-PDX234.conf')]:
            link = entries[ucm + name]
            require(link.issym() and link.linkname == boot + suffix, name)


def verify(plan):
    payload = plan / 'payload'
    reuse = versions(BUILD / 'payload/reuse')
    for name in ('hapticd', 'libgusb', 'fprintd', 'qrtr', 'rmtfs', 'tqftpserv'):
        del reuse[name]
    require(set(reuse) == {'droidloom-base'}, 'unexpected historical baseline')
    require(versions(payload / 'reuse') == reuse, 'unexpected reused packages')
    original = versions(BUILD / 'payload/expected')
    require(RETIRED <= original.keys(), 'baseline changed')
    expected = {k: v for k, v in original.items() if k not in RETIRED}
    files = {}
    for lock in (BUILD / 'packages.tsv', RELEASE / 'legacy.lock'):
        for row in lock.read_text().splitlines():
            name, version, file, sha = row.split()
            if name not in RETIRED:
                require(expected[name] == version, name)
                files[file] = sha
    sha, wallet = (ROOT / 'src/wlan/wallet.sha256').read_text().splitlines()[0].split()
    files[wallet] = sha
    zsha, zfile = (ROOT / 'src/platform/zram.sha256').read_text().splitlines()[0].split()
    files[zfile] = zsha
    expected['zram-generator'] = '1.2.1-1'
    expected['kwalletmanager'] = wallet.removeprefix('kwalletmanager-').removesuffix('-aarch64.pkg.tar.xz')
    expected['libfprint'] = '1.94.100-2'
    local = {}
    for line in (ROOT / 'src/platform/biometrics.sha256').read_text().splitlines():
        sha, archive = line.split()
        files[archive] = sha
        local[archive.split('-', 1)[0]] = archive
    modem = ROOT / 'packages/pdx234-linux-msm'
    pins = dict(reversed(row.split()) for row in
                (ROOT / 'src/platform/msm.sha256').read_text().splitlines())
    require(len(pins) == 3, 'modem archive count')
    for name, source, arch in [('device-sony-pdx234', DEVICE, 'any'),
                               ('pdx234-upgrade-guard', RELEASE, 'any'),
                               ('qrtr', modem, 'aarch64'), ('rmtfs', modem, 'aarch64'),
                               ('tqftpserv', modem, 'aarch64'),
                               ('pdx234-keymint', ROOT/'packages/pdx234-keymint', 'aarch64'),
                               ('pdx234-hexagonrpc', ROOT/'packages/pdx234-hexagonrpc', 'aarch64')]:
        lines = (source / 'PKGBUILD').read_text().splitlines()
        fields = dict(line.split('=', 1) for line in lines if line.startswith(('pkgver=', 'pkgrel=')))
        version = fields['pkgver'] + '-' + fields['pkgrel']
        expected[name] = version
        archive, = payload.glob(f'{name}-{version}-{arch}.pkg.tar.*')
        local[name] = archive.name
        files[archive.name] = (pins[archive.name] if source == modem else
                               digest(plan.parent / 'repo' / archive.name))
    require(versions(payload / 'expected') == expected, 'unexpected change from archived root')
    require(set(files) == {p.name for p in payload.glob('*.pkg.tar.*')}, 'archive list mismatch')
    require(len(files) + len(reuse) == len(expected), 'archive count mismatch')
    for name, sha in files.items():
        file = payload / name
        require(file.is_file() and not file.is_symlink() and digest(file) == sha, name)
    check_config(payload, local)
    print(f'root verified: {len(files)} packages + {len(reuse)} reused, no retired packages')


if __name__ == '__main__':
    verify(Path(sys.argv[1]).resolve(strict=True))
