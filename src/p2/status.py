import sys,struct,time,dbus as d
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'sony-radio'))
import cellular as c
c.bus=d.SystemBus()
om=c.iface(c.MM,'/org/freedesktop/ModemManager1','org.freedesktop.DBus.ObjectManager')
for path,ifs in om.GetManagedObjects(timeout=5).items():
    if c.MODEM not in ifs:continue
    m=ifs[c.MODEM]
    print('qcom',m['Plugin']=='qcom-soc','MM slot',int(m.get('PrimarySimSlot',0)),'slot count',len(m.get('SimSlots',[])))
    msg=ifs.get(c.MODEM+'.Messaging',{})
    print('messaging',bool(msg),'pending',len(msg.get('Messages',[])),'storage',int(msg.get('DefaultStorage',0)))
    if msg:
        states=[]
        for p in msg.get('Messages',[])[:50]:
            try:states.append(int(c.prop(c.MM,p,c.MM+'.Sms','State')))
            except d.DBusException:continue
        print('SMS states',states)
ports={}
for line in c.run('qrtr-lookup').splitlines():
    cols=line.split()[:5]
    if len(cols)==5 and all(x.isnumeric() for x in cols):
        svc,_,inst,node,port=map(int,cols)
        if node==0 and (svc not in ports or inst==0):ports[svc]=port
for storage in (0,1):
    try:
        raw=c.request(ports[5],0x31,bytes([1,1,0,storage,17,1,0,1]))[1]
        print('WMS',storage,'entries',struct.unpack_from('<I',raw)[0])
    except Exception as ex:print('WMS unavailable',type(ex).__name__)
