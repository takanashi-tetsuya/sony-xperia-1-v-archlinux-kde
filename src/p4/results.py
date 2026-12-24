"""Check on-device camera diagnostics without accessing any image data."""
import re
import sys
from pathlib import Path

folder=Path(__file__).resolve().parents[2]/'build/p4'
if len(sys.argv)!=2 or not sys.argv[1].isdecimal():
    sys.exit('Use results.py <test build number>')
def read(op):
    return (folder/f'{op}{sys.argv[1]}.log').read_text()
def require(ok,reason):
    if not ok:
        sys.exit(reason)
check=read('check')
for item in ('pdx234-cci active','braun inactive','native camera installed'):
    require(item in check.splitlines(),item)
sizes={'imx563':'3024 4032','imx888':'3000 4000','imx650':'3024 4048',
       'imx650-long':'3024 4048','imx650-mid':'3024 4048','imx663':'3024 4032'}
for op in ('video','ui','photo'):
    log=read(op)
    require(not re.search(r'failed|timed out|timeout after|WouldBlock|Traceback|panic|^.*ERROR (?!V4L2 .*Unable to get rectangle)',log,re.M),op+' error')
    require(log.count('session released after')==1,op+' session')
    require(log.count('(vulkan dmabuf)')==4,op+' GPU')
    require(log.count('Xperia RAW imx650 ')==1,op+' reopened telephoto')
    for lens,dims in sizes.items():
        if op!='photo' and lens=='imx650-mid':
            continue
        if op=='video':
            pattern=f'^video {lens} 36 '+ ' '.join(str(int(x)//4) for x in dims.split())+'$'
        elif op=='ui':
            pattern=rf'^Qt Quick shutter {lens} {dims} [0-9]+ frames$'
        else:
            pattern=rf'^{lens} [0-9]+ frames focus request {lens!="imx663"} JPEG {dims}$'
        require(re.search(pattern,log,re.M),op+' '+lens)
    if op=='video':
        require('movie 768 1024 frames 60 AAC channels 2' in log,'codec')
    else:
        require(log.count('from 16 frames:')==(5 if op=='ui' else 6),op+' bracket')
    if op=='ui':
        require('tmpfs cleanup confirmed' in log,'cleanup')
    print(op,'OK')
