"""Run under dbus-run-session, away from a real system bus."""
import os,sys,subprocess,time
import dbus,dbus.service,dbus.mainloop.glib
from gi.repository import GLib
os.environ['DBUS_SYSTEM_BUS_ADDRESS']=os.environ['DBUS_SESSION_BUS_ADDRESS']
busname='org.steinerd'
iface=busname+'.Sensors1'
props='org.freedesktop.DBus.Properties'
api='net.hadess.SensorProxy'
class Fake(dbus.service.Object):
    pos='normal'
    count=0
    @dbus.service.method(props,in_signature='ss',out_signature='v')
    def Get(self,i,k):
        assert i==iface
        return {'HasOrientation':dbus.Boolean(True),'Orientation':self.pos}[k]
    @dbus.service.method(iface,in_signature='s',out_signature='')
    def Claim(self,k):
        assert k=='orientation'
        self.count+=1
    @dbus.service.method(iface,in_signature='s',out_signature='')
    def Release(self,k):
        assert k=='orientation'
        self.count-=1
    @dbus.service.signal(props,signature='sa{sv}as')
    def PropertiesChanged(self,i,changed,invalidated):pass
    @dbus.service.method(iface,in_signature='s',out_signature='i')
    def Set(self,k):
        self.pos=k
        self.PropertiesChanged(iface,{'Orientation':k},[])
        return self.count
if len(sys.argv)>1:
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    b=dbus.SessionBus()
    name=dbus.service.BusName(busname,b)
    f=Fake(b,'/org/steinerd')
    GLib.MainLoop().run()
else:
    b=dbus.SessionBus()
    def wait(pred):
        for _ in range(80):
            if pred():return
            time.sleep(.025)
        raise TimeoutError
    procs=[]
    try:
        procs.append(subprocess.Popen([sys.executable,__file__,'mock']))
        wait(lambda:b.name_has_owner(busname))
        fake=dbus.Interface(b.get_object(busname,'/org/steinerd'),iface)
        procs.append(subprocess.Popen(['./host-sensor']))
        wait(lambda:b.name_has_owner(api))
        cli=lambda c:dbus.Interface(c.get_object(api,'/net/hadess/SensorProxy'),api)
        p=dbus.Interface(b.get_object(api,'/net/hadess/SensorProxy'),props)
        assert p.Get(api,'HasAccelerometer')
        cli(b).ClaimAccelerometer()
        b2=dbus.SessionBus(private=True)
        cli(b2).ClaimAccelerometer()
        for edge in ('normal','left-up','bottom-up','right-up','normal'):
            assert fake.Set(edge)==1
            wait(lambda:p.Get(api,'AccelerometerOrientation')==edge)
        cli(b).ReleaseAccelerometer()
        assert fake.Set('normal')==1
        b2.close()
        wait(lambda:fake.Set('normal')==0)
        print('OK: four physical orientations, two clients, release on disconnect')
    finally:
        for p in reversed(procs):p.terminate();p.wait(timeout=2)
