"""Two independent peers on a private bus, fake MM and amplifiers. No real calls."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import runpy, subprocess, sys
from unittest.mock import patch
import dbus
from dbus.mainloop.glib import DBusGMainLoop
from dbus.mainloop import NULL_MAIN_LOOP
from gi.repository import GLib

src=Path(__file__).resolve().parents[1]
if len(sys.argv)>1:
    sys.path.insert(0,str(src.parent/'build'/sys.argv[1]/'tree/7.3.7-pdx234-p0/libexec/mobile'))
    import agent, route
    assert Path(agent.__file__).parent==Path(sys.path[0])
env=runpy.run_path(str(src/'telephony/test-speaker.py'))
agent,route=env['agent'],env['route']
mix=env['Mixer']()
agent.ctl=route.ctl=mix
route.card=mix.card
route.select=mix.select
agent.calls=lambda:[(8,None,1,'active')]
DBusGMainLoop(set_as_default=True)
loop=GLib.MainLoop()
def client(address):
    bus=dbus.bus.BusConnection(address,mainloop=NULL_MAIN_LOOP)
    try:
        obj=bus.get_object('org.mobian_project.CallAudio','/org/mobian_project/CallAudio',introspect=False)
        audio=dbus.Interface(obj,'org.mobian_project.CallAudio')
        props=dbus.Interface(obj,'org.freedesktop.DBus.Properties')
        def state(on):
            values=props.GetAll('org.mobian_project.CallAudio',timeout=3)
            assert values['AudioMode']==1 and values['MicState']==0
            assert isinstance(values['SpeakerState'],dbus.UInt32) and values['SpeakerState']==on
            assert mix('R AMP Enable Switch')==('on' if on else 'off')
        assert audio.SelectMode(dbus.UInt32(1),timeout=3)
        assert audio.MuteMic(True,timeout=3)
        state(False)
        for on in (True,True,False,True,False):
            assert audio.EnableSpeaker(on,timeout=3)
            state(on)
        mix.v['R DSP1 Protection 4fa00 HALO_STATE']='0,0,0,0'
        assert not audio.EnableSpeaker(True,timeout=3)
        state(False)
    finally:
        bus.close()
        GLib.idle_add(loop.quit)
with subprocess.Popen(['dbus-daemon','--session','--nofork','--print-address=1'],stdout=subprocess.PIPE,text=True) as daemon:
    try:
        address=daemon.stdout.readline().strip()
        assert address.startswith('unix:')
        bus=dbus.bus.BusConnection(address)
        a=agent.Agent(bus)
        a.audio=agent.Audio(bus,a)
        with patch.object(Path,'is_file',return_value=True),patch.object(Path,'read_text',return_value='closed'),ThreadPoolExecutor(1) as worker:
            task=worker.submit(client,address)
            GLib.timeout_add_seconds(15,loop.quit)
            loop.run()
            task.result(timeout=4)
            agent.calls=lambda:[]
            a.update()
            assert mix('Voice Call Switch')=='off' and mix.profile.startswith('HiFi')
        bus.close()
    finally:
        daemon.terminate()
print('Private CallAudio bus: mode, mute, speaker, protection rollback, hangup OK')
