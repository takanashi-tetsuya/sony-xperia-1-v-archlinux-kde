"""Check the ARM archive and signature of every official input offline."""
import base64,hashlib,json,subprocess,concurrent.futures
from pathlib import Path
if not __debug__:raise SystemExit(1)
b=Path(__file__).resolve().parents[1]/'build'
keys=b/'keyrings'
revoked=''.join(f.read_text() for f in keys.glob('*-revoked'))
def check(item):
    n,p=item
    assert p['NAME']==[n] and p['ARCH'][0] in ('aarch64','any')
    a=b/'payload'/p['FILENAME'][0]
    sig=b/'pkgs'/(a.name+'.sig')
    assert a.parent==b/'payload' and a.stat().st_size==int(p['CSIZE'][0]),n
    assert hashlib.sha256(a.read_bytes()).hexdigest()==p['SHA256SUM'][0],n
    assert sig.read_bytes()==base64.b64decode(p['PGPSIG'][0]),n
    q=subprocess.run(['gpgv','--keyring',keys/'archlinuxarm.bin','--keyring',keys/'archlinux.bin','--status-fd','1',sig,a],capture_output=True,text=True,check=True)
    sigs=[s.split()[2] for s in q.stdout.splitlines() if s.startswith('[GNUPG:] VALIDSIG ')]
    assert len(sigs)==1 and sigs[0] not in revoked,n
    return n+' '+p['VERSION'][0]
plan=json.loads((b/'plan.json').read_text())
with concurrent.futures.ThreadPoolExecutor(5) as ex:
    verified=set(ex.map(check,sorted(plan.items())))
other=set((b/'payload/expected').read_text().splitlines())-verified
assert len(verified)==718 and len(other)==24
assert not any(x.startswith(('denial ', 'phonewave-system ', 'phonewave-image ')) for x in other)
print('Verified',len(verified),'Arch Linux ARM package signatures,',len(other),'separate inputs')
