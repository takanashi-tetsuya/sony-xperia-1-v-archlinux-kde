"""Check the exact migration file set, including every locally built ELF."""
import hashlib
import tarfile
from pathlib import Path


def verify(tree):
    src = Path(__file__).resolve().parent
    base = tree / 'migration'
    names = {'clone', 'apply', 'manage', 'display-summary', 'inputs.sha256', 'modem-upgrade'}
    for name in names:
        assert (base / name).read_bytes() == (src / name).read_bytes()
    hw = 'pdx234-hardware-1-1-aarch64.pkg.tar.gz'
    locked = {file: sha for sha, file in
              (line.split() for line in (src/'inputs.sha256').read_text().splitlines())}
    assert len(locked) == 8
    assert (base/'msm.sha256').read_bytes() == (src.parent/'platform/msm.sha256').read_bytes()
    names.add('msm.sha256')
    for line in (base/'msm.sha256').read_text().splitlines():
        digest, name = line.split()
        locked[name] = digest
    assert len(locked) == 11
    locked[hw] = hashlib.sha256((base/hw).read_bytes()).hexdigest()
    assert set(base.iterdir()) == {base / n for n in names | set(locked) | {'packages.sha256'}}
    assert (base/'packages.sha256').read_text() == ''.join(
        f'{digest}  {name}\n' for name, digest in sorted(locked.items()))
    for name, digest in locked.items():
        assert hashlib.sha256((base/name).read_bytes()).hexdigest() == digest
    files = (src.parents[1]/'packages/pdx234-hardware/files').read_text().splitlines()
    prefix = 'usr/lib/pdx234-hardware/'
    with tarfile.open(base/hw) as pkg:
        expected = {prefix + name for name in files + ['sha256']}
        metadata = {'.BUILDINFO', '.PKGINFO', '.MTREE'}
        assert {f.name for f in pkg if not f.isdir()} == expected | metadata
        for name in files:
            item = pkg.getmember(prefix + name)
            assert item.isfile() and item.uid == item.gid == 0
            assert item.mode == (tree / name).stat().st_mode & 0o777
            assert pkg.extractfile(item).read() == (tree / name).read_bytes(), name
    return {'migration'} | {'migration/' + item.name for item in base.iterdir()}
