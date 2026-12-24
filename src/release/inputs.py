"""Verify machine-local dependencies without copying their contents into Git."""
from pathlib import Path
import hashlib
import json
import os
import sys
import subprocess

LOCK = Path(__file__).with_name('inputs.lock')
ARCHIVE = Path(os.environ['D'])
PROJECT = Path(os.environ['X'])


def fingerprint(path):
    state = hashlib.sha256()
    files = [path] if path.is_file() else sorted(path.rglob('*'))
    if not files:
        raise FileNotFoundError(path)
    for file in files:
        state.update(os.fsencode(file.relative_to(path)) + b'\0')
        state.update(str(file.lstat().st_mode).encode() + b'\0')
        if file.is_symlink():
            state.update(os.fsencode(file.readlink()))
        elif file.is_file():
            with file.open('rb') as stream:
                state.update(hashlib.file_digest(stream, 'sha256').digest())
        elif not file.is_dir():
            raise ValueError(file)
        state.update(b'\0')
    return state.hexdigest()


def verify_platform(base, groups=None):
    expected = json.loads(LOCK.with_name('platform.lock').read_text())
    for group in expected if groups is None else groups:
        folder = base/group
        if folder.is_symlink() or not folder.is_dir():
            sys.exit(f'Missing {group} inputs. See docs/DEPENDENCIES.md')
        digest = fingerprint(folder)
        # Alternative speaker input for ROM haptics only. Preserve the old
        # manifest for legacy imports. Output digests remain mandatory.
        if (group == 'cirrus' and os.environ.get('PDX234_HAPTICS', 'rom') == 'rom'
                and digest in (
                    '78f70af63fc65f735af336145f75a21992d84ec9a5466f26dbb05e18fe8599d8',
                    '532db06637a21dfd83b3177919b5afae7b0b48def8d8fba500c24ef217248276',
                    '4b4c441bb8d7c1d80b1af2e0394c8921687df3d84d8efadc3027aa44e62efb63',
                )):
            continue
        if digest != expected[group]:
            sys.exit(f'Platform input drift: {group}')


def arch_snapshot():
    for name in ('build/db', 'build/keyrings'):
        path = PROJECT/name
        if path.is_symlink() or not path.is_dir():
            sys.exit(f'Run src/release/import-arch.py to prepare {name}')
        yield name, path


def inputs():
    yield from arch_snapshot()
    yield 'platform/manifest', LOCK.with_name('platform.lock')
    for rel in ('candidate/p0/sdp.cpio',
                'candidate/modem/qms-full/rc2/boot.img',
                'candidate/mobile/firmware/qcom/a740_sqe.fw',
                'candidate/mobile/firmware/qcom/gmu_gen70200.bin',
                'candidate/mobile/firmware/qcom/sm8550/Sony/yodo/a740_zap.mbn'):
        yield 'archive/' + rel, ARCHIVE / rel
    for rel in ('payload/expected','packages.tsv','p6/current','mm/obj','mm/sms','p6/arch/libfprint-2.so.2',
                'p6/xperia-authorize','p6/kde-enroll-auth','p6/helper'):
        yield 'build/' + rel, PROJECT / 'build' / rel
    for rel in ('p4/usr/include/libcamera', 'p4/usr/lib/libcamera.so.0.7.2',
                'p4/usr/lib/libcamera-base.so.0.7.2','mm/root/usr/lib/libm.so.6',
                'mm/root/usr/lib/libstdc++.so.6.0.35'):
        yield 'build/' + rel, PROJECT / 'build' / rel
    yield 'tools/avbtool', Path(os.environ['PDX_BOOT_TOOLS'])/'bin/avbtool'


def git(path, *args):
    return subprocess.check_output(['git', '-C', path, *args], text=True).strip()


def sources():
    # A drift barrier for legacy artifacts. A matching pair cannot prove how
    # these binaries were originally produced.
    results = {}
    for path in ('packages/xperia-fingerprint', 'src/p6', 'src/telephony', 'src/p2',
                 'src/boot/et617-park.patch'):
        results[path] = git(PROJECT, 'rev-parse', 'HEAD:' + path)
    for path in (PROJECT/'build/plasma-dialer', PROJECT/'build/spacebar',
                 ARCHIVE/'candidate/fingerprint/libfprint-build/libfprint'):
        if Path(git(path,'rev-parse','--show-toplevel')).resolve() != path.resolve():
            raise ValueError('Expected separate checkout '+str(path))
        if git(path, 'status', '--porcelain', '--untracked-files=all'):
            raise ValueError('Changed external inputs '+str(path))
        results[path.name] = git(path,'rev-parse','HEAD')
    return results


def main():
    base = Path(os.environ['PDX_INPUTS'])
    if sys.argv[1:2] == ['--platform']:
        if not sys.argv[2:] or 'pacman' in sys.argv[2:]:
            pins = json.loads(LOCK.read_text())
            for name, path in arch_snapshot():
                if fingerprint(path) != pins[name]:
                    sys.exit(f'Arch snapshot drift: {name}')
        verify_platform(base, sys.argv[2:] or None)
        return
    mode = os.environ.get('PDX234_HAPTICS', 'rom')
    if mode == 'rom':
        verify_platform(base, ('board', 'radio', 'cirrus'))
        # Neither the waveform cache nor Prince PM/XY is a ROM build input.
        amp = base/'dsp'
        if amp.is_symlink() or not amp.is_dir():
            sys.exit('Missing speaker DSP inputs')
        sys.path.insert(0, str(PROJECT/'packages/xperia-cirrus'))
        from franklin_streams import residual_kind
        parts = [amp/'cs35l45.pm', amp/'cs35l45.xy']
        if any(p.is_symlink() or not p.is_file() for p in parts):
            sys.exit('Missing speaker DSP inputs')
        try:
            residual_kind(*(p.read_bytes() for p in parts))
        except ValueError as error:
            sys.exit(str(error))
    elif mode == 'prince':
        verify_platform(base, ('board', 'radio', 'haptics', 'cirrus', 'dsp'))
    else:
        sys.exit('Unknown PDX234_HAPTICS')
    current = {name: fingerprint(path) for name, path in inputs()}
    current.update({'source/' + name: rev for name, rev in sources().items()})
    if sys.argv[1:] == ['--print']:
        print(json.dumps(current, sort_keys=True, indent=2))
        return
    if sys.argv[1:]:
        sys.exit('usage: inputs.py [--print | --platform [GROUP ...]]')
    expected = json.loads(LOCK.read_text())
    mismatches = [name for name in expected.keys() | current.keys()
                  if expected.get(name) != current.get(name)]
    if mismatches:
        sys.exit('Input drift: ' + ', '.join(sorted(mismatches)))
    print(len(current), 'input groups verified')


if __name__ == '__main__':
    main()
