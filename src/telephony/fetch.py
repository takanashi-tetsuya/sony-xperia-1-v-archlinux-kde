import sys,subprocess as sp,json,hashlib,base64,concurrent.futures as cf,time
from pathlib import Path
if sys.argv[1:]==['--haptics']:
    data=json.load(open(Path(__file__).resolve().parents[1]/'p3/packages.json'))
    if set(data)!={'feedbackd','libgmobile','gsound'}:raise ValueError('unexpected package')
elif sys.argv[1:]==['--sms']:
    data=json.load(open(Path(__file__).resolve().parents[1]/'p2/packages.json'))
    if set(data)!={'c-ares'}:raise ValueError('unexpected package')
else:
    data={n:p for n,p in json.load(open(Path(__file__).with_name('sources.json'))).items() if n in ('kpeople','libphonenumber','callaudiod','protobuf','abseil-cpp','extra-cmake-modules')}
    if len(data)!=6:raise ValueError("incomplete package manifest")
roots=['https://mirrors.ustc.edu.cn/archlinuxarm','https://mirrors.tuna.tsinghua.edu.cn/archlinuxarm','https://de3.mirror.archlinuxarm.org']
def get(n):
    x=data[n];f=Path('pkgs')/x['FILENAME'][0];s=Path(str(f)+'.sig')
    assert f.parent==Path('pkgs') and x['ARCH'][0] in ('aarch64','any')
    if not s.exists():s.write_bytes(base64.b64decode(x['PGPSIG'][0]))
    def valid():
        return f.is_file() and f.stat().st_size==int(x['CSIZE'][0]) and hashlib.sha256(f.read_bytes()).hexdigest()==x['SHA256SUM'][0]
    if f.exists() and not valid():raise ValueError('bad cache')
    if not valid():
        for r in roots:
            url=r+'/aarch64/'+x['repo']+'/'+f.name
            if not sp.call(['curl','-fsSL','--proto','=https','--connect-timeout','9','--max-time','180','-o',f,url],stderr=sp.DEVNULL) and valid():break
    if not valid():raise ValueError('download')
    a=sp.run(['gpgv','--keyring',str(Path('keyrings/archlinuxarm.bin').resolve()),'--keyring',str(Path('keyrings/archlinux.bin').resolve()),'--status-fd','1',s,f],capture_output=True,text=True)
    if a.returncode or 'VALIDSIG' not in a.stdout:raise ValueError(a.stderr[:160])
    signer=a.stdout.split('VALIDSIG ')[1].split()[0]
    if any(signer in f.read_text() for f in Path('keyrings').glob('*-revoked')):raise ValueError('revoked')
    return signer
with cf.ThreadPoolExecutor(8) as pool:
    ns=sorted(data,key=lambda n:0 if n in ('plasma-mobile','plasma-workspace','kwin','plasma-settings','plasma-keyboard','qt6-base','modemmanager') else 1)
    tasks={pool.submit(get,n):n for n in ns};bad=[]
    for t in cf.as_completed(tasks):
        if t.exception():bad.append(tasks[t]);print('FAIL',tasks[t],t.exception(),flush=True)
        else:print('OK',tasks[t],t.result(),flush=True)
    print('failed:',bad)
    if bad:sys.exit(1)
