"""Assemble an offline, versioned subset of the ALARM archives for the Xperia build."""
import base64
import concurrent.futures
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

project = Path(os.environ['X'])
build = project / 'build'
src = project / 'src'
keys = build / 'keyrings'
extras = {'c-ares','callaudiod','libphonenumber','kpeople','feedbackd','libgmobile','gsound'}


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def inputs():
    path = build / 'packages.tsv'
    # Use the same path/mode/content fingerprint as release/inputs.py.
    import runpy
    fingerprint = runpy.run_path(str(src / 'release/inputs.py'))['fingerprint']
    if fingerprint(path) != json.loads((src/'release/inputs.lock').read_text())['build/packages.tsv']:
        raise ValueError('unreviewed package manifest')
    files = {}
    for row in path.read_text().splitlines():
        name, version, file, sha = row.split()
        if name in files:
            raise ValueError(name)
        files[name] = (version,build/'pkgs'/file,sha)
    # Keep archived packages.tsv immutable. New manifests include the KCM directly.
    if 'kwalletmanager' not in files:
        sha, filename = (src/'wlan/wallet.sha256').read_text().splitlines()[0].split()
        if not filename.startswith('kwalletmanager-') or not filename.endswith('-aarch64.pkg.tar.xz'):
            raise ValueError('invalid wallet package name')
        version = filename.removeprefix('kwalletmanager-').removesuffix('-aarch64.pkg.tar.xz')
        files['kwalletmanager'] = (version, build/'pkgs'/filename, sha)
    for rel in ('p2/packages.json','p3/packages.json','telephony/sources.json'):
        for name, item in json.loads((src/rel).read_text()).items():
            if name not in extras:
                continue
            if name in files:
                raise ValueError(name)
            files[name] = (item['VERSION'][0],build/'mm/pkgs'/item['FILENAME'][0],item['SHA256SUM'][0])
    if not extras <= files.keys():
        raise ValueError('missing extras')
    return files


def verify(task):
    name, source, out, sha, signature = task
    shutil.copyfile(source,out)
    if digest(out) != sha:
        raise ValueError('hash '+name)
    sig = Path(str(out)+'.sig')
    sig.write_bytes(base64.b64decode(signature,validate=True))
    result = subprocess.run(['gpgv','--keyring',keys/'archlinuxarm.bin','--keyring',keys/'archlinux.bin',
                             '--status-fd','1',sig,out],capture_output=True,text=True,check=True)
    signatures = [s.split()[2:] for s in result.stdout.splitlines() if s.startswith('[GNUPG:] VALIDSIG ')]
    if len(signatures)!=1 or any(k in f.read_text() for k in (signatures[0][0],signatures[0][-1])
                                 for f in keys.glob('*-revoked')):
        raise ValueError('signer '+name)


def assemble(stage):
    files = inputs()
    tasks = []
    manifest = []
    for repo in ('core','extra','alarm'):
        out = stage/'aarch64'/repo
        out.mkdir(parents=True)
        db = out/(repo+'.db')
        with tarfile.open(build/'db'/db.name,'r:gz') as old, tarfile.open(db,'w') as new:
            for row in old:
                if not row.isfile() or not row.name.endswith('/desc'):
                    continue
                data = old.extractfile(row).read()
                fields = {lines[0]:lines[1] for s in data.decode().split('\n\n')
                          if len(lines:=s.splitlines())>=2}
                name = fields['%NAME%']
                if name not in files:
                    continue
                version, source, sha = files.pop(name)
                if (fields['%VERSION%'],fields['%FILENAME%'],fields['%SHA256SUM%']) != (version,source.name,sha):
                    raise ValueError('metadata mismatch '+name)
                if fields['%ARCH%'] not in ('aarch64','any') or row.name != name+'-'+version+'/desc':
                    raise ValueError('unexpected package '+name)
                info = tarfile.TarInfo(row.name)
                info.size = len(data)
                new.addfile(info,io.BytesIO(data))
                tasks.append((name,source,out/source.name,sha,fields['%PGPSIG%']))
                manifest.append(f'{name} {version}')
        if not any(t[2].parent==out for t in tasks):
            db.unlink()
    if files:
        raise ValueError(sorted(files))
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        list(pool.map(verify,tasks))
    (stage/'versions').write_text(''.join(s+'\n' for s in sorted(manifest)))
    checks = stage/'SHA256SUMS'
    checks.write_text(''.join(f'{digest(p)}  {p.relative_to(stage)}\n'
                              for p in sorted(stage.rglob('*')) if p.is_file()))
    return digest(checks)


def main():
    root = build/'snapshots'
    root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)/'snapshot'
        ident = assemble(stage)
        dest = root/ident
        if dest.exists():
            if digest(dest/'SHA256SUMS') != ident:
                raise ValueError('modified snapshot')
            subprocess.run(['sha256sum','--strict','--quiet','-c','SHA256SUMS'],cwd=dest,check=True)
        else:
            stage.rename(dest)
        print(dest)


if __name__=='__main__':
    main()
