"""Replay call transitions with a simulated MM service on a private session bus."""
import os, sys, time, subprocess
from pathlib import Path
import dbus, dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'voice'))
import route, agent
assert os.environ.get('DBUS_SESSION_BUS_ADDRESS','').startswith('unix:')
assert os.environ['DBUS_SYSTEM_BUS_ADDRESS']==os.environ['DBUS_SESSION_BUS_ADDRESS']
DBusGMainLoop(set_as_default=True)
bus=dbus.SessionBus()
loop=GLib.MainLoop()
root='/org/freedesktop/ModemManager1'
path=root+'/Call/1'
voice=root+'/Modem/0'
name=route.MM

if sys.argv[1:]==['agent']:
    # Use the real agent loop and a zero-hardware backend. No access to ALSA.
    import runpy
    class FakeRoute:
        speaker=False
        def start(self): print('start',flush=True)
        def stop(self): print('stop',flush=True)
        def adjust(self,*a): print('adjust',flush=True)
    route.Route=FakeRoute
    import callvolume
    from unittest.mock import Mock
    callvolume.load=lambda _: callvolume.DEFAULTS.copy()
    callvolume.Bridge=lambda _: Mock()
    runpy.run_path(agent.__file__,run_name='__main__')
    sys.exit(0)

class Root(dbus.service.Object):
    @dbus.service.method('org.freedesktop.DBus.ObjectManager',out_signature='a{oa{sa{sv}}}')
    def GetManagedObjects(self):
        paths=[path] if call.state else []
        return {voice:{route.VOICE:{'Calls':dbus.Array(paths,signature='o')}}}

class Voice(dbus.service.Object):
    @dbus.service.signal(route.VOICE,signature='o')
    def CallAdded(self,p):pass
    @dbus.service.signal(route.VOICE,signature='o')
    def CallDeleted(self,p):pass

class Call(dbus.service.Object):
    state=0
    direction=1
    @dbus.service.method(route.PROPS,in_signature='ss',out_signature='v')
    def Get(self,iface,prop):
        assert iface==route.CALL
        return dbus.Int32({'State':self.state,'Direction':self.direction,'StateReason':0}[prop])
    @dbus.service.signal(route.CALL,signature='iiu')
    def StateChanged(self,old,new,reason):pass

owner=dbus.service.BusName(name,bus,do_not_queue=True)
obj=Root(bus,root)
monitor=Voice(bus,voice)
call=Call(bus,path)
proc=subprocess.Popen([sys.executable,'-IBu',__file__,'agent'],stdout=subprocess.PIPE,text=True)
steps=iter([(1,3,2),(1,4,42),(1,0,1),(2,1,1),(2,2,1),(2,4,12),(2,0,1)])
def step():
    try:
        direction,new,delay=next(steps)
    except StopIteration:
        loop.quit()
        return False
    old=call.state
    call.direction=direction
    call.state=new
    if not old:monitor.CallAdded(path)
    if new:call.StateChanged(old,new,0)
    else:monitor.CallDeleted(path)
    print('transition',round(time.monotonic(),2),direction,new,flush=True)
    GLib.timeout_add(delay*1000,step)
    return False
GLib.timeout_add(900,step)
try:loop.run()
finally:
    proc.terminate()
    result=proc.communicate(timeout=4)[0].splitlines()
print(result)
expected=['XperiaVoice starting','start','adjust','XperiaVoice active','stop','XperiaVoice idle']
assert result==expected*2+['stop'], result
