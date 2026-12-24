"""One-time, offline extraction of the private inputs for an Arch build.

Run with src/env loaded. The destination must be new. An imported tree never
replaces an existing one and ordinary builds never invoke this importer.
"""
from pathlib import Path
import argparse
import os
import runpy
import shutil
import tempfile
import subprocess
import sys

HERE = Path(__file__).resolve().parent
VERSION = '7.3.7-pdx234-p0'


SENSORS = ('imx563', 'imx650', 'imx663', 'imx888')
FROM_SOURCE = {
    'kernel', 'System.map', 'config', 'pdx234-dap',
    'firmware/cs40l25a_a2h.bin', 'firmware/cs40l25a_a2h.wmfw',
    'firmware/cirrus/cs35l45-dsp1-spk-prot-xperia-pdx234-l.wmfw',
    *(f'firmware/cirrus/cs35l45-dsp1-spk-prot-xperia-pdx234-{s}.bin' for s in ('l', 'r')),
    'systemd/system/pdx234-audio.service.d', 'firmware/cs40l20.bin',
    'firmware/cirrus/cs35l45-dsp1-spk-prot-xperia-pdx234-r.wmfw',
    *(f'firmware/sony/pdx234/{name}.bin' for name in SENSORS),
    'firmware/ath12k/WCN7850/hw2.0/qdss.cfg',
    'libexec/nfc-owner', 'libexec/nfc-register', 'libexec/nfc-presence.py',
    'libexec/pdx234_nci.ko', 'libexec/shutter',
    'systemd/system/pdx234-nfc.service',
    'systemd/system/multi-user.target.wants/pdx234-nfc.service',
}


def exclude_sources(root):
    def ignore(folder, names):
        relative = Path(folder).relative_to(root)
        return [name for name in names if str(relative/name) in FROM_SOURCE
                or (relative == Path('.') and name.startswith('modules.'))]
    return ignore


def copy(source, target, *, ignore=None):
    target.parent.mkdir(exist_ok=True, parents=True)
    if source.is_symlink():
        target.symlink_to(source.readlink())
    elif source.is_dir():
        shutil.copytree(source, target, symlinks=True, ignore=ignore)
    elif source.is_file():
        shutil.copy2(source, target)
    else:
        raise FileNotFoundError(source)


def haptics(source, dest):
    table = source/'firmware/cs40l20.bin'
    if table.is_symlink() or not table.is_file():
        raise ValueError('Expected an original CS40L25 wavetable')
    compiler = HERE.parents[1]/'packages/xperia-haptics/wavetable.py'
    samples = runpy.run_path(str(compiler))['extract'](table.read_bytes())
    dest.mkdir()
    (dest/'samples').write_bytes(samples)


def board(archive, dest):
    # Kernel output is installed separately.
    base = archive/'candidate/plasma/clean7/tree'/VERSION
    for name in ('phone.conf', 'stock-firmware.conf',
                 'stock-firmware.sha256', 'firmware', 'hexagonrpcd/socinfo',
                 'qcom-qms-compat', 'plasma-data/kwin'):
        copy(base/name, dest/name, ignore=exclude_sources(base))
    for name in ('71-pdx234-torch.rules', 'board.py', 'cci-late', 'mobile-defaults',
                 'stock-firmware'):
        copy(base/'libexec'/name, dest/'libexec'/name)
    units = Path('systemd/system')
    for name in ('hexagonrpcd-stock-sensors@adsp.service.d/pdx234.conf',
                 'pdx234-camera.service',
                 'pdx234-charge-restore.service',
                 'pdx234-torch.service', 'qcom-qms-compat.service',
                 'rmtfs.service.d/pdx234.conf'):
        copy(base/units/name, dest/units/name)
    for target, services in [('multi-user', ['pdx234-audio', 'pdx234-camera', 'pdx234-charge-restore',
                                             'pdx234-sleep', 'qcom-qms-compat']),
                             ('sockets', ['pdx234-gatekeeper']), ('sysinit', ['pdx234-torch'])]:
        for service in services:
            suffix = '.socket' if target == 'sockets' else '.service'
            name = units/(target + '.target.wants')/(service + suffix)
            copy(base/name, dest/name, ignore=exclude_sources(base))
    for name in ('tad-ro', 'libmiscta.so', 'internet.toml'):
        copy(base/'dmail'/name, dest.parent/'radio'/name)


def root_inputs(legacy, dest):
    for name in ('usr/bin/pacman', 'usr/bin/pacman-conf', 'usr/bin/repo-add',
                 'usr/lib/x86_64-linux-gnu/libalpm.so.16',
                 'usr/lib/x86_64-linux-gnu/libalpm.so.16.0.0'):
        copy(legacy/'tools'/name, dest/'pacman'/name)
    for name in ('ALPM_DB_VERSION', 'droidloom-base-0.1.0-49'):
        copy(legacy/'local'/name, dest/'droidloom'/'local'/name)
    for row in (HERE/'legacy.lock').read_text().splitlines():
        name, version, filename, _ = row.split()
        copy(legacy/'extract/pdx-plasma'/filename, dest/'droidloom'/filename)


def bench(legacy, dest):
    trial = legacy/'trial7/tree'/VERSION
    for name in ('rotation.pub', 'rotation-host', 'usb_ready.py', 'rotation-panel.py', 'kde-check.py'):
        copy(trial/'libexec'/name, dest/'libexec'/name)
    unit = 'systemd/system/rotation-test.service'
    copy(trial/unit, dest/unit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--without-bench', action='store_true',
                        help='omit all paired USB inputs for clean-only builds')
    parser.add_argument('--from-cache', type=Path,
                        help='migrate an earlier local input directory without the original archive')
    args = parser.parse_args()
    os.umask(0o022)
    archive = Path(os.environ['D'])
    target = Path(os.environ['PDX_INPUTS'])
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        staging = Path(tmp)/'inputs'
        staging.mkdir(mode=0o700)
        groups = ['board', 'radio', 'pacman', 'droidloom']
        if not args.without_bench:
            groups.append('bench')
        if args.from_cache:
            for name in groups:
                source = args.from_cache/name
                if source.is_symlink() or not source.is_dir():
                    raise ValueError(f'Expected a real directory for {name}')
                ignore = exclude_sources(source) if name == 'board' else None
                copy(source, staging/name, ignore=ignore)
        else:
            board(archive, staging/'board')
            legacy = archive/'candidate/plasma'
            root_inputs(legacy, staging)
            if 'bench' in groups:
                bench(legacy, staging/'bench')
        base = (args.from_cache/'board' if args.from_cache else
                archive/'candidate/plasma/clean7/tree'/VERSION)
        for name in ('haptics', 'cirrus', 'dsp'):
            src = args.from_cache/name if args.from_cache else None
            if src and src.is_symlink():
                raise ValueError(f'Expected a real directory for {name}')
            if name == 'dsp' and src and src.is_dir():
                fingerprint = runpy.run_path(str(HERE/'inputs.py'))['fingerprint']
                migrations = {
                    'c4ae2e40693f267b518da77e6b2906902cb806052e4b4be0bc2b1f63c190791d': 'migrate-v15',
                    '896a42aa702f6fe9564b0b7ac669699c941cc564588890564b098137bb6eaecc': 'migrate-v14',
                    'ce2566e8fc1a8133abe5e3ca8f7c026812e5a95ce0c2b3a5e4bcfd0c04a4477e': 'migrate-v13',
                    '558011dc51db5908309eb388f13844eea83aaf366eca6ac67dd95c6165c5f86d': 'migrate-v12',
                    '7ce6dcb66c541dd1ef5153f699a3a640828402c8a6d8183ce5e85258189f3901': 'migrate-v11',
                    '8d933ad680074933530e81e795397613f5081bbb0b385b00e20910f9a3ed5314': 'migrate-v10',
                    'cb9fef40ddd96d4c1fbdcc8bd9bd3bf20d649cba88e2cd949a5ebb432fae8709': 'migrate-v6',
                    'c18494ae6d39aece1360c9cd27ed5213998d5988a6f2d5ad4e989e39e7cc4c09': 'migrate-v7',
                    'a14bd8179a8b537acc4938837d1048989d0aa09131d3dcecfd18123f4d950e95': 'migrate-v8',
                    '859ccf02d894df09e315ccaf37b3df04ddad6c34294d4d6cca85d98619d7aff7': 'migrate-v9',
                }
                migration = migrations.get(fingerprint(src))
                if migration:
                    tool = HERE.parents[1]/'packages/xperia-cirrus/image.py'
                    subprocess.run([sys.executable, '-IB', tool, migration, src,
                                    staging/name], check=True)
                else:
                    copy(src, staging/name)
            elif src and src.is_dir():
                copy(src, staging/name)
            elif name == 'haptics':
                haptics(base, staging/name)
            else:
                tool = HERE.parents[1]/'packages/xperia-cirrus'/(
                    'image.py' if name == 'dsp' else 'tool.py')
                subprocess.run([sys.executable, '-IB', tool, 'import', base/'firmware',
                                staging/name], check=True)
            groups.append(name)
        for folder in staging.rglob('*'):
            if not folder.is_symlink() and folder.is_dir():
                folder.chmod(0o755)
        runpy.run_path(str(HERE/'inputs.py'))['verify_platform'](staging, groups)
        staging.rename(target)
    print('Imported verified private inputs into', target)


if __name__ == '__main__':
    main()
