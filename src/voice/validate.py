"""Fail closed on stale Sony VCPM tag mappings in the compiled MVSA."""
from pathlib import Path
import struct, sys

def require(ok, msg):
    if not ok: raise ValueError(msg)

def validate(profile):
    header=struct.unpack_from('<10I',profile)
    require(header[:2]==(0x4153564d,2),'bad MVSA')
    magic,version,rx,tx=struct.unpack_from('<4I',profile,40)
    require((magic,version)==(0x504f564d,1) and rx+tx+16==header[2],'bad MVOP')
    for side,begin,size in [('rx',56,rx),('tx',56+rx,tx)]:
        g=profile[begin:begin+size]
        require(size and len(g)==size,'truncated graph')
        idx=0
        modules={}
        tags=[]
        while idx<size:
            dst,pid,length,err=struct.unpack_from('<4I',g,idx)
            p=idx+16
            idx=p+((length+7)&~7)
            require(not err and idx<=size,'invalid graph block')
            if pid not in (0x08001002,0x08001162):continue
            count,=struct.unpack_from('<I',g,p)
            end=p+length
            p+=4
            for _ in range(count):
                if pid==0x08001002:
                    sg,container,n=struct.unpack_from('<3I',g,p)
                    p+=12
                    for _ in range(n):
                        module,iid=struct.unpack_from('<2I',g,p)
                        require(iid not in modules,'duplicate module')
                        modules[iid]=(sg,module)
                        p+=8
                else:
                    require(dst==4,'bad VCPM destination')
                    sg,n=struct.unpack_from('<2I',g,p)
                    p+=8
                    for _ in range(n):
                        prop,size_bytes=struct.unpack_from('<2I',g,p)
                        p+=8
                        require(prop==0x080011b2,'unknown VCPM metadata')
                        num,=struct.unpack_from('<I',g,p)
                        require(size_bytes==4+num*8,'bad tag array')
                        p+=4
                        for _ in range(num):
                            tag,iid=struct.unpack_from('<2I',g,p)
                            tags.append((sg,tag,iid))
                            p+=8
            require(p==end,'bad graph array length')
        require(tags,'missing VCPM tags')
        for sg,tag,iid in tags:
            require(iid in modules and modules[iid][0]==sg,
                    f'{side} tag {tag:#x} references missing module {iid:#x} in {sg:#x}')
        if side=='tx':
            require([modules[i][1] for _,t,i in tags if t==0x080011ad]==[0x0700103c],
                    'TX requires exactly one Smart Sync')
if __name__=='__main__':
    validate(Path(sys.argv[1]).read_bytes())
