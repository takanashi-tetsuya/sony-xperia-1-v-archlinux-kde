"""Read-only PDX234 format checks. Refuse to certify mixed images as independent."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import shutil
import tempfile
import struct
import subprocess
import sys

def check(ok, detail):
    if not ok:
        raise ValueError(detail)

def blocks(data):
    i = 0
    while i < len(data):
        t, size = struct.unpack_from('<II', data, i)
        i += 8
        check(i + size <= len(data), 'truncated ath12k record')
        yield t, data[i:i+size]
        i += (size + 3) & ~3
    check(i == len(data), 'bad ath12k padding')

def board(folder):
    blob = (folder/'board-2.bin').read_bytes()
    check(blob[:20] == b'QCA-ATH12K-BOARD' + bytes(4), 'ath12k header')
    outer = list(blocks(blob[20:]))
    check([t for t, _ in outer] == [0, 1], 'board/regdb tags')
    for t, rec in outer:
        parts = list(blocks(rec))
        check([k for k, _ in parts] == [0, 1], 'ath12k name/data tags')
        check(parts[0][1].endswith(b'qmi-chip-id=2,qmi-board-id=49'), 'board id')
        val = parts[1][1]
        if t == 0:
            check(val.startswith(b'\x7fELF'), 'board ELF')
        else:
            check(val == (folder/'regdb.bin').read_bytes(), 'inconsistent regulatory data')
        print('WCN7850', ['board ELF', 'regdb'][t], len(val))
    generator = Path(__file__).resolve().parents[2]/'packages/pdx234-wcn/qdss.py'
    check((folder/'qdss.cfg').read_bytes() == subprocess.check_output(
        [sys.executable,'-IB',str(generator)]), 'unexpected QDSS policy')

def bluetooth(fw):
    for name, kind in [('hmtbtfw20.tlv',1), ('hmtnv20.b31',2)]:
        b = (fw/'qca'/name).read_bytes()
        check(b[0] == kind and int.from_bytes(b[1:4],'little') == len(b)-4, name)
        if kind == 1:
            print('BT firmware bytes', len(b)-4)
            continue
        i = 4
        tags = 0
        while i < len(b):
            _, length = struct.unpack_from('<HH', b, i)
            i += 12 + length
            tags += 1
        check(i == len(b), 'BT NVM length')
        print('BT NVM records', tags)  # Do not print NVM values.

def cirrus(p):
    b = p.read_bytes()
    check(b[:4] in (b'WMFW', b'WMDR'), str(p))
    i = struct.unpack_from('<I', b, 4)[0]
    check(16 <= i <= len(b), 'Cirrus header')
    pm = 0
    records = 0
    while i < len(b):
        if b[:4] == b'WMFW':
            addr, size = struct.unpack_from('<II', b, i)
            if addr >> 24 == 0x10:  # WMFW_HALO_PM_PACKED
                pm += size
            i += 8 + size
        else:
            size = struct.unpack_from('<I', b, i + 16)[0]
            i += 20 + ((size + 3) & ~3)
        records += 1
    check(i == len(b), 'Cirrus block length')
    print(p.name, b[:4].decode(), records, 'records, program bytes', pm)

def digest(path):
    check(path.is_file() and not path.is_symlink(), str(path))
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def module_tree(root, manifest, development):
    # Compare with the exact installed bytes including build IDs. Only dev
    # permits instrumented copies, each identified by its own build receipt.
    expected = {}
    for line in manifest.read_text().splitlines():
        value, name = line.split('  ', 1)
        path = Path(name)
        check(not path.is_absolute() and '..' not in path.parts and path not in expected, name)
        expected[path] = value
    for record, name in (
            ('pdx234-mhi.sha256', 'kernel/drivers/bus/mhi/host/mhi.ko.zst'),
            ('pdx234-wlan.sha256', 'kernel/drivers/net/wireless/ath/ath12k/ath12k.ko.zst')):
        path = Path(name)
        receipt = root/record
        if receipt.exists():
            check(development and not receipt.is_symlink() and path in expected, record)
            matches = [line.split()[0] for line in receipt.read_text().splitlines()
                       if line.endswith('/' + path.name)]
            check(len(matches) == 1, record)
            expected[path] = matches[0]
    sensors = {Path('kernel/drivers/media/i2c')/f'imx{n}.ko.zst' for n in (563, 650, 663, 888)}
    installed = {p.relative_to(root) for p in (root/'kernel').rglob('*')
                 if p.is_symlink() or not p.is_dir()}
    base = {p for p in expected if p.parts[0] == 'kernel'}
    check(len(base) == 956 and installed == base | sensors, 'unexpected kernel module set')
    for name, value in expected.items():
        check(digest(root/name) == value, f'kernel build mismatch: {name}')

    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp)/'lib/modules'/root.name
        shutil.copytree(root/'kernel', copy/'kernel')
        for name in ('modules.order', 'modules.builtin', 'modules.builtin.modinfo'):
            shutil.copyfile(root/name, copy/name)
        subprocess.run(['depmod', '-b', temp, root.name], check=True)
        for item in copy.glob('modules.*'):
            check(digest(item) == digest(root/item.name), f'index mismatch: {item.name}')
        for name in ('imx563', 'imx650', 'imx663', 'imx888', 'q6apm-dai', 'ath12k', 'mhi'):
            result = subprocess.check_output(['modprobe', '-C', '/dev/null', '--show-depends',
                                              '-d', temp, '-S', root.name, name])
            check(b'insmod ' in result, f'unresolved module: {name}')
    print('Verified 960 modules, rebuilt indexes and resolved device dependencies')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('build', type=Path)
    args = parser.parse_args()
    d = args.build.resolve()
    root = d/'tree/7.3.7-pdx234-p0'
    fw = root/'firmware'
    check(hashlib.sha256((d/'boot.img').read_bytes()).hexdigest() ==
          (d/'boot.sha256').read_text().split()[0], 'image digest')
    for sensor in ['imx563','imx650','imx663','imx888']:
        mode = fw/'sony/pdx234'/(sensor+'.bin')
        check(not (mode.exists() or mode.is_symlink()), str(mode))
        module = root/'kernel/drivers/media/i2c'/(sensor+'.ko.zst')
        check(not subprocess.check_output(['modinfo','-F','firmware',module]).strip(), sensor)
        data = subprocess.check_output(['zstd','-dc',module])
        check(data[:4] == b'\x7fELF' and struct.unpack_from('<H',data,18)[0] == 183, sensor)
        check(all(symbol not in data for symbol in
                  [b'request_firmware', b'firmware_request', b'release_firmware',
                   (sensor+'.bin').encode()]), sensor)
        print(sensor, 'ARM64, no external mode loader')
    outputs = Path(__file__).resolve().parents[2]/'build/stock-local/series'
    receipt = dict(line.split('=', 1) for line in (root/'pdx234-build').read_text().splitlines())
    check(receipt['series'].isdecimal(), 'invalid build series')
    objects = outputs/receipt['series']
    check((objects/'commit').read_text().strip() == receipt['commit'], 'driver commit')
    expected = {f'imx{s}.ko.zst': root/f'kernel/drivers/media/i2c/imx{s}.ko.zst'
                for s in ('563','650','663','888')}
    expected.update({name: root/'libexec'/name for name in ('pdx234_nci.ko','nfc-owner','shutter')})
    expected['qdss.cfg'] = fw/'ath12k/WCN7850/hw2.0/qdss.cfg'
    expected['speaker-eq.so'] = root/'libexec/speaker-eq.so'
    mode_file = objects/'haptics-mode'
    mode = mode_file.read_text().strip() if mode_file.exists() else 'prince'
    check(mode in ('prince', 'rom'), 'unknown haptic mode')
    if mode == 'prince':
        expected['cs40l20.bin'] = fw/'cs40l20.bin'
        expected['tuning/cs40l25a_a2h.bin'] = fw/'cs40l25a_a2h.bin'
        expected['programs/cs40l25a_a2h.wmfw'] = fw/'cs40l25a_a2h.wmfw'
    else:
        check(not any('cs40' in p.name.lower() for p in fw.rglob('*')), 'unexpected haptic firmware')
        module = root/'kernel/drivers/input/misc/cs40l25.ko.zst'
        data = subprocess.check_output(['zstd', '-dc', module])
        check(data == (objects/'rom/cs40l25.ko').read_bytes(), 'ROM module mismatch')
        check(all(key not in data for key in (b'cs_dsp', b'firmware', b'wmfw')), 'ROM loader dependency')
        check(b'CS40L25A B1 Basic ROM' in data, 'wrong haptic driver')
        check(not any((root/'libexec'/f).exists() for f in
                      ('rom-check', 'rom-measure.py', 'rom-sampler.so', 'rom-feedback',
                       'rom-inspect')), 'private haptics measurement payload')
        check(not any('cs40' in s.lower() for s in (root/'config').read_text().splitlines()
                      if s.startswith('CONFIG_EXTRA_FIRMWARE=')), 'embedded haptic firmware')
        check(not subprocess.check_output(['modinfo','-F','depends',module]).strip(),
              'unexpected haptics dependency')
    for side in ('l', 'r'):
        name = f'cirrus/cs35l45-dsp1-spk-prot-xperia-pdx234-{side}.bin'
        expected['tuning/' + name] = fw/name
    name = 'cirrus/cs35l45-dsp1-spk-prot-xperia-pdx234-l.wmfw'
    expected['programs/' + name] = fw/name
    lines = (objects/'SHA256SUMS').read_text().splitlines()
    check(len(lines) == len(expected), 'driver receipt length')
    for line in lines:
        digest, name = line.split()
        target = expected.pop(name)
        check(not target.is_symlink() and hashlib.sha256(target.read_bytes()).hexdigest() == digest, name)
    check(not expected, 'incomplete driver receipt')
    for name in ('pdx234-dap', 'systemd/system/pdx234-audio.service.d/dap.conf'):
        check(not (root/name).exists() and not (root/name).is_symlink(), name)
    check(not list(root.rglob('*dap*.so')), 'unexpected DAP library')
    pins = Path(__file__).resolve().parents[2]/'packages/xperia-audio/cirrus.sha256'
    rows = pins.read_bytes().splitlines(keepends=True)
    if mode == 'rom':
        rows = [row for row in rows if b'  cirrus/cs35' in row]
        check(len(rows) == 4, 'missing speaker digests')
    subprocess.run(['sha256sum', '--strict', '--quiet', '-c', '-'], cwd=fw, check=True,
                   input=b''.join(rows))
    print('Verified', len(lines), 'local outputs, haptics', mode, 'against', receipt['commit'][:10])
    module_tree(root, objects/'kernel.sha256', d.name == 'dev' + receipt['series'])
    nci = root/'libexec/pdx234_nci.ko'
    check(not subprocess.check_output(['modinfo','-F','alias',nci]).strip(), 'automatic NCI loading')
    check(subprocess.check_output(['modinfo','-F','depends',nci]).strip() == b'nci', 'NCI dependency')
    for name in ('nfc-owner', 'shutter'):
        binary = root/'libexec'/name
        check(binary.read_bytes()[:6] == b'\x7fELF\x02\x01', name)
        check(b'INTERP' not in subprocess.check_output(['readelf','-l',binary]), name)
    board(fw/'ath12k/WCN7850/hw2.0')
    bluetooth(fw)
    for p in sorted([*fw.glob('cs40*'), *fw.glob('cirrus/cs35*')]):
        cirrus(p)
    for m in ['stock-firmware.sha256','sony-radio/firmware.sha256']:
        groups = Counter(line.split()[-1].split('.')[0] for line in (root/m).read_text().splitlines())
        print(m,dict(groups))
    print('Embedded', next(s for s in (root/'config').read_text().splitlines()
                            if s.startswith('CONFIG_EXTRA_FIRMWARE=')))
    for component in ['sony/pdx234/egisap.mbn',
                      'qcom/sm8550/Sony/pdx234/vpu30_4v.mbn']:
        if (fw/component).is_file():
            print('Retained', component)
    for directory in ['qcom-qms-compat', 'sony-radio']:
        print(directory, 'shared objects', len(list((root/directory).rglob('*.so'))))
    print('Mixed image. This audit checks format and dependencies, not hardware compatibility.')

if __name__ == '__main__':
    main()
