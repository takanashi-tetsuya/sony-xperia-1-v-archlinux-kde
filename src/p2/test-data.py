import sys, struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import cellular as c
cfg=dict(apn='internet.test',user='test',password='test',mcc=999,mnc=[5],group=7)
n={1:bytes([1,0,1,0,0]),16:bytes([1]),18:struct.pack('<HHB',999,5,0)}
gid=bytes([1,0,7])
assert c.eligible(n,gid,cfg)
for field,raw in [(16,b''),(16,bytes([0])),(1,bytes(5)),(18,b''),(18,bytes(5))]:
    assert not c.eligible({**n,field:raw},gid,cfg)
assert not c.eligible(n,gid[:2],cfg)
assert not c.eligible(n,bytes([1,0,8]),cfg)
for probe in (True,False):
    s=c.settings('TEST',cfg,probe)
    assert s['gsm']['home-only'] and not s['connection']['autoconnect']
    for k in ('ipv4','ipv6'):
        assert s[k]['route-metric']>1000 and bool(s[k].get('never-default'))==probe
    m=c.d.lowlevel.MethodCallMessage('org.freedesktop.NetworkManager','/org/freedesktop/NetworkManager',c.NM,'AddAndActivateConnection2')
    m.append(s,'/dev','/',{'persist':'volatile'},signature='a{sa{sv}}ooa{sv}')
print('Carrier selection, roaming rejection, no autoconnect, route metrics and D-Bus types OK')

card="Primary GW: slot '1', application '2'\nCard state: 'present'\n"
assert c.active_sim1(card)
assert not c.active_sim1(card.replace("slot '1'", "slot '2'"))
assert not c.active_sim1(card+card)
