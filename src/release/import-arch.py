"""Localize the frozen ALARM databases and signing keyrings without changing trust."""
import json
import os
from pathlib import Path
import runpy
import shutil
import tempfile

here = Path(__file__).resolve().parent
fingerprint = runpy.run_path(str(here/'inputs.py'))['fingerprint']
pins = json.loads((here/'inputs.lock').read_text())
root = Path(os.environ['X'])/'build'


def check(path, name):
    if path.is_symlink() or not path.is_dir() or fingerprint(path) != pins['build/' + name]:
        raise SystemExit(f'Unexpected Arch snapshot for {name}')


def localize(name):
    dest = root/name
    if dest.exists() and not dest.is_symlink():
        check(dest, name)
        return
    source = Path(os.environ['D'])/'candidate/plasma'/name
    if dest.is_symlink() and dest.resolve(strict=True) != source.resolve(strict=True):
        raise SystemExit(f'Refusing unrelated link at {dest}')
    check(source, name)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        staged = Path(tmp)/name
        shutil.copytree(source, staged, symlinks=True)
        check(staged, name)
        # Keep the original link until the verified directory is in place.
        old = Path(tmp)/'previous'
        if dest.is_symlink():
            dest.rename(old)
        try:
            staged.rename(dest)
        except BaseException:
            if old.is_symlink():
                old.rename(dest)
            raise
    check(dest, name)


if __name__ == '__main__':
    root.mkdir(exist_ok=True)
    for item in ('db', 'keyrings'):
        localize(item)
    print('Local ALARM databases and keyrings verified')
