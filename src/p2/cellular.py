"""SIM1-only NetworkManager profile from Sony's carrier settings, no autoconnect."""
from pathlib import Path
import dbus as d
import re, socket, struct, subprocess as sp, sys, time, tomllib, uuid

MM='org.freedesktop.ModemManager1'
NM='org.freedesktop.NetworkManager'
ROOT='/org/freedesktop/NetworkManager'
MODEM=MM+'.Modem'
DEV=NM+'.Device'
AC=NM+'.Connection.Active'
PROFILE='Xperia SIM1'
BASE=Path(__file__).resolve().parent
def check(v,why):
    if not v: raise ValueError(why)

def run(*args):
    return sp.check_output(args,stderr=sp.DEVNULL,text=True,timeout=6)
def iface(dest,path,api):
    return d.Interface(bus.get_object(dest,path,introspect=False),api)
def prop(dest,path,api,key):
    return iface(dest,path,'org.freedesktop.DBus.Properties').Get(api,key,timeout=4)
def request(port,msg,payload=b''):
    # Only NAS serving system and UIM EF_GID1 read. Do not request the IMSI.
    with socket.socket(socket.AF_QIPCRTR,socket.SOCK_DGRAM) as s:
        peer=(0,port)
        s.settimeout(3)
        s.sendto(struct.pack('<BHHH',0,1,msg,len(payload))+payload,peer)
        data,source=s.recvfrom(4096)
        check(peer==source and struct.unpack_from('<BHHH',data)==(2,1,msg,len(data)-7),'QMI response')
        i=7
        fields={}
        while i<len(data):
            key,n=struct.unpack_from('<BH',data,i)
            i+=3
            check(i+n<=len(data),'QMI length')
            fields[key]=data[i:i+n]
            i+=n
        check(fields.get(2)==bytes(4),'QMI result')
        return fields

def eligible(nas,gid,cfg):
    srv=nas.get(1,b'')
    plmn=nas.get(0x12,b'')
    if len(srv)<5 or srv[0]!=1 or srv[2]!=1 or nas.get(16)!=b'\1' or len(plmn)<5:return False
    mcc,mnc=struct.unpack_from('<HH',plmn)
    return (mcc==cfg['mcc'] and mnc in cfg['mnc'] and len(gid)>2 and
            int.from_bytes(gid[:2],'little')==len(gid)-2 and gid[2]==cfg['group'])

def active_sim1(raw):
    # Match the actual primary GW session and reject ambiguous dual-card setups.
    return bool(re.search(r"(?m)^\s*Primary GW:\s*slot '1', application '[0-9]+'",raw)
                and len(re.findall(r"Card state:\s*'present'",raw))==1)
def modem():
    om=iface(MM,'/org/freedesktop/ModemManager1','org.freedesktop.DBus.ObjectManager')
    objects=om.GetManagedObjects(timeout=5)
    modems=[(p,x) for p,x in objects.items() if MODEM in x]
    check(len(modems)==1,'modem count')
    path,ifs=modems[0]
    m=ifs[MODEM]
    check(str(m['Plugin'])=='qcom-soc','modem plugin')
    check(active_sim1(run('qmicli','-d','qrtr://0','--uim-get-card-status')),'SIM1 hardware selection')
    check(ifs[MODEM+'.Modem3gpp']['RegistrationState']==1,'home registration')
    check(not ifs[MODEM+'.Voice'].get('Calls',[]),'call present')
    check(not any(x.get(MM+'.Bearer',{}).get('Connected') for x in objects.values()),'already connected')
    sim=prop(MM,m['Sim'],MM+'.Sim','SimIdentifier')
    check(bool(sim),'SIM unavailable')
    return path,sim

def identity():
    path,sim=modem()
    cfg=tomllib.loads((BASE/'internet.toml').read_text())
    check(cfg['apn']=='uqmobile.jp' and cfg['user'] and cfg['password'],'carrier profile')
    ports={}
    for line in run('qrtr-lookup').splitlines():
        cols=line.split()[:5]
        if len(cols)==5 and all(x.isnumeric() for x in cols):
            svc,_,inst,node,port=map(int,cols)
            if node==0 and (svc not in ports or inst==0):ports[svc]=port
    check(Path('/sys/class/net/rmnet_ims0').exists(),'IMS link not ready')
    nas=request(ports[3],0x24)
    gid=request(ports[11],0x20,bytes([1,2,0,0,0,2,7,0,0x3e,0x6f,4,0,0x3f,0xff,0x7f,3,4,0,0,0,0,0])).get(17,b'')
    check(eligible(nas,gid,cfg),'carrier verification')
    return path,sim,cfg

def settings(sim,cfg,probe=False):
    out={'connection':{'id':PROFILE+(' probe' if probe else ''),'type':'gsm','uuid':str(uuid.uuid4()),
                       'autoconnect':False,'metered':d.UInt32(1)},
         'gsm':{'sim-id':str(sim),'home-only':True,'auto-config':False,'apn':cfg['apn'],
                'username':cfg['user'],'password':cfg['password']}}
    for key in ('ipv4','ipv6'):
        ip={'method':'auto','route-metric':d.Int64(1600),'may-fail':True}
        if probe:
            ip.update({'never-default':True,'ignore-auto-dns':True,'ignore-auto-routes':True})
            if key=='ipv4':
                ip['may-fail']=False
        out[key]=ip
    return d.Dictionary({k:d.Dictionary(v,signature='sv') for k,v in out.items()},signature='sa{sv}')

def setup():
    path,sim,cfg=identity()
    nm=iface(NM,ROOT+'/Settings',NM+'.Settings')
    # Never rewrite user profiles. Publish one volatile manual entry per boot.
    for obj in nm.ListConnections(timeout=4):
        con=iface(NM,obj,NM+'.Settings.Connection').GetSettings(timeout=4)
        if con['connection']['type']=='gsm':
            print('Existing cellular profile retained')
            return
    nm.AddConnection2(settings(sim,cfg),d.UInt32(2),d.Dictionary({},signature='sv'),timeout=8)
    print('SIM1 manual profile ready')

if __name__=='__main__':
    bus=d.SystemBus()
    for i in range(25):
        try:
            setup()
            break
        except Exception as e:
            if i==24:
                print('Profile deferred',str(e) if type(e) is ValueError else type(e).__name__)
                sys.exit(1)
            time.sleep(3)
