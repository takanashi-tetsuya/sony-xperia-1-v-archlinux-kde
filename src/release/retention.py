"""Report redundant staging trees. Never delete boot images, diagnostics or caches."""
import hashlib
from pathlib import Path
import re
import subprocess

root = Path(__file__).resolve().parents[2]


def git(*args):
    return subprocess.check_output(['git','-C',root,*args],text=True).strip()


def main():
    tags = set(git('tag','--list').splitlines())
    series = sorted(int(t[3:]) for t in tags if re.fullmatch(r'dev[0-9]+',t))
    # Older series lack dependable source provenance. Keep their entire trees.
    protected = set(series[-3:])
    protected.update(n for n in series if f'tested/dev{n}' in tags)
    total = 0
    for n in series:
        if n < 83 or n in protected:
            continue
        tag = git('tag','--list',f'dev{n}','--format=%(contents)').splitlines()
        for kind in ('clean','test','dev'):
            folder = root/'build'/f'{kind}{n}'
            image = folder/'boot.img'
            tree = folder/'tree'
            if any(f.is_symlink() for f in (folder,image,tree)) or not tree.is_dir() or not image.is_file():
                continue
            with image.open('rb') as stream:
                sha = hashlib.file_digest(stream,'sha256').hexdigest()
            if f'{sha}  {folder.name}/boot.img' not in tag:
                continue
            size = int(subprocess.check_output(['du','-sx','--block-size=1',tree]).split()[0])
            print(tree.relative_to(root),size)
            total += size
    print(f'Report only, protected series {sorted(protected)}, staging upper estimate {total/2**30:.2f} GiB')


if __name__=='__main__':
    main()
