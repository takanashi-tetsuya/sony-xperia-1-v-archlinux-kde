"""Build only local images for the unlocked XQ-DQ72 test device."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from layout import digest, make_prefix, validate


def run(*args):
    return subprocess.check_output(args)


def inventory(root):
    result = {}
    for path in root.rglob('*'):
        if path.is_symlink():
            value = ('link', path.readlink())
        elif path.is_file():
            value = ('file', digest(path))
        elif path.is_dir():
            value = ('directory',)
        else:
            raise ValueError(path)
        result[path.relative_to(root)] = (path.lstat().st_mode, value)
    return result


def pack(base, folder, kernel):
    out = folder / 'boot.img'
    if out.exists():
        raise FileExistsError(out)
    prefix = make_prefix(base, kernel)
    info = run('avbtool','info_image','--image',base).decode()
    props = re.findall(r"^\s*Prop: (\S+) -> '(.*?)'$",info,re.M)
    salt = re.search(r'^\s*Salt:\s+([a-f0-9]+)$',info,re.M)[1]
    rollback = re.search(r'^Rollback Index:\s+(\d+)$',info,re.M)[1]
    if len(props) != 3:
        raise ValueError('unexpected AVB properties')
    size = str(base.stat().st_size)
    limit = int(run('avbtool','add_hash_footer','--partition_size',size,'--calc_max_image_size'))
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        work = Path(tmp)
        tree = folder / 'tree'
        erofs = work / 'support.erofs'
        run('mkfs.erofs','-Uf902019a-51fa-4e59-84fa-425c23568ad1','-T1',
            '--all-root','-zlzma,level=9','-C131072',erofs,tree)
        if len(prefix) + erofs.stat().st_size > limit:
            raise ValueError('kernel + EROFS too large for AVB footer')
        run('fsck.erofs','--extract='+str(work/'inspect'),erofs)
        if inventory(tree) != inventory(work/'inspect'):
            raise ValueError('EROFS contents or permissions changed')
        image = work / 'boot.img'
        image.write_bytes(prefix + erofs.read_bytes())
        run('avbtool','add_hash_footer','--image',image,'--partition_size',size,
            '--partition_name','boot','--algorithm','NONE','--hash_algorithm','sha256',
            '--salt',salt,'--rollback_index',rollback,
            *[arg for k,v in props for arg in ('--prop',k+':'+v)])
        run('avbtool','verify_image','--image',image)
        validate(image,base,prefix)
        (folder/'prefix').write_bytes(prefix)
        image.rename(out)
        print('prefix',len(prefix),'erofs',erofs.stat().st_size,'sha256',digest(out))


if __name__ == '__main__':
    pack(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv)==4 else None)
