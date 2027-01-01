"""Follow ModemManager independent of the dialer window. No dial or answer methods."""
from pathlib import Path
import signal, sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from route import Route, calls, ctl, check, MM
import callvolume
import dbus, dbus.service
from gi.repository import GLib
from dbus.mainloop.glib import DBusGMainLoop

API='org.xperia.Voice'
PATH='/org/xperia/Voice'
LIVE={'dialing','alerting','active','held'}
OUTPUT=LIVE-{'held'}
DIALER='org.kde.telephony.DialerUtils'
DIALER_PATH='/org/kde/telephony/DialerUtils/tel/mm'


class Agent(dbus.service.Object):
    def __init__(self,session):
        self.owner=dbus.service.BusName(API,session,do_not_queue=True)
        super().__init__(session,PATH)
        self.route=Route()
        self.state='idle'
        self.levels=callvolume.DEFAULTS.copy()
        self.volume=self.levels['receiver']
        self.silent=False
        self.bridge=None
        self.settings=None
        self.muted=False
        self.keys=set()

    @dbus.service.signal(API,signature='sub')
    def Changed(self,state,volume,muted):pass

    @dbus.service.method(API,out_signature='sub')
    def Status(self):
        return self.state,self.volume,self.muted

    def publish(self,state):
        self.state=state
        if state!='active' and self.bridge:
            self.bridge.stop()
        self.Changed(*self.Status())
        self.audio.notify()
        print('XperiaVoice',state,flush=True)

    @dbus.service.method(API,in_signature='ub')
    def Set(self,volume,muted):
        check(self.state=='active' and 0<=volume<=7,'no active route')
        check(any(r[3] in LIVE for r in calls()),'call ended')
        try:self.route.adjust(int(volume),bool(muted),audible=not self.silent)
        except Exception:
            self.close()
            self.publish('error')
            raise
        self.muted=bool(muted)
        if self.volume != volume:
            self.remember(int(volume))
            if self.bridge:
                self.bridge.sync()
        self.publish('active')

    def remember(self, level):
        self.volume = level
        self.levels['speaker' if self.route.speaker else 'receiver'] = level
        if self.settings:
            callvolume.save(self.settings, self.levels)

    def output_change(self, level, silent):
        if self.state != 'active':
            return
        try:
            if not any((int(idx),str(direction)) in self.keys and state in LIVE
                       for idx,_,direction,state in calls()):
                return
            self.route.playback(level, silent, self.silent)
        except Exception:
            self.close()
            self.publish('error')
            return
        self.silent = silent
        if level != self.volume:
            self.remember(level)
        self.Changed(*self.Status())
        print('XperiaVoice playback', self.volume, int(silent), flush=True)

    def speaker(self,enable):
        keys=self.keys.copy()
        def live():
            return any((int(idx),str(direction)) in keys and state in (OUTPUT if enable else LIVE)
                       for idx,_,direction,state in calls())
        if self.state!='active' or not keys:return False
        try:
            if enable and not self.route.speaker and not live():return False
            changed = self.route.speaker != bool(enable)
            target = self.levels['speaker' if enable else 'receiver']
            self.route.set_speaker(bool(enable), live, level=target,
                                   receiver_level=self.levels['receiver'], audible=not self.silent)
        except Exception as exc:
            print('XperiaVoice output rejected',type(exc).__name__,
                  str(exc) if type(exc) is RuntimeError else '',flush=True)
            if not self.route.ready:
                self.publish('error')
            else:self.audio.notify()
            return False
        if changed:
            self.volume = target
            self.Changed(*self.Status())
            if self.bridge:
                self.bridge.sync()
        self.audio.notify()
        print('XperiaVoice output', 'speaker' if self.route.speaker else 'receiver',flush=True)
        return True

    def close(self):
        if self.bridge:
            self.bridge.stop()
        self.silent=False
        self.volume=self.levels['receiver']
        try:
            self.route.stop()
        except Exception as exc:
            print('XperiaVoice cleanup',type(exc).__name__,flush=True)
            self.publish('error')
            return False
        self.muted=False
        return True

    def update(self,*args):
        try:
            states={(int(c[0]),str(c[2])):c[3] for c in calls() if c[3] in LIVE}
            keys=set(states)
        except dbus.DBusException:
            keys=set()
        if not keys:
            if self.state!='idle' and self.close():self.publish('idle')
            self.keys=keys
        elif not self.keys or self.keys.isdisjoint(keys):
            if (self.keys or self.state!='idle') and not self.close():return True
            self.keys=keys
            self.publish('starting')
            try:
                self.route.start()
                if not any((int(c[0]),str(c[2])) in keys and c[3] in LIVE for c in calls()):
                    if self.close(): self.publish('idle')
                    self.keys=set()
                else:
                    self.route.adjust(self.volume,False)
                    self.publish('active')
                    if self.bridge:
                        self.bridge.start()
            except Exception as exc:
                print('XperiaVoice start',type(exc).__name__,str(exc) if type(exc) is RuntimeError else '',flush=True)
                self.close()
                self.publish('error')
        else:
            self.keys=keys
            if self.state=='active' and self.bridge:
                if not self.bridge.process:
                    self.bridge.start()
                elif self.bridge.index is None:
                    self.bridge.refresh()
            if self.state=='active' and self.route.speaker:
                # Do not carry hands-free into a held call or wired insertion.
                try: wired=ctl('Headphone Jack')!='off'
                except Exception:wired=True
                if wired:
                    if self.close():self.publish('error')
                elif not OUTPUT.intersection(states.values()):
                    self.speaker(False)
                    GLib.timeout_add(100,self.audio.sync_dialer)
        return True


AUDIO='org.mobian_project.CallAudio'
PROPS='org.freedesktop.DBus.Properties'

class Audio(dbus.service.Object):
    """Session callaudio API. Only route when MM confirms a real live call."""
    def __init__(self,session,agent):
        self.agent=agent
        self.session=session
        self.owner=dbus.service.BusName(AUDIO,session,do_not_queue=True)
        super().__init__(session,'/org/mobian_project/CallAudio')

    @dbus.service.method(PROPS,in_signature='s',out_signature='a{sv}')
    def GetAll(self,iface):
        if iface!=AUDIO:return {}
        return dict(AudioMode=dbus.UInt32(int(self.agent.state=='active')),
                    MicState=dbus.UInt32(int(not self.agent.muted)),
                    SpeakerState=dbus.UInt32(int(self.agent.state=='active' and self.agent.route.speaker)))

    @dbus.service.method(PROPS,in_signature='ss',out_signature='v')
    def Get(self,iface,prop):return self.GetAll(iface)[prop]

    @dbus.service.signal(PROPS,signature='sa{sv}as')
    def PropertiesChanged(self,iface,values,invalid):pass

    def sync_dialer(self):
        # Plasma caches the requested mode, including if libcallaudio rejects
        # a request. Ask it to re-read CallAudio after PropertiesChanged.
        try:
            if self.session.name_has_owner(DIALER):
                obj=self.session.get_object(DIALER,DIALER_PATH,introspect=False)
                obj.fetchSpeakerMode(dbus_interface=DIALER,reply_handler=lambda:None,
                                     error_handler=lambda err:None,timeout=2)
        except dbus.DBusException:pass
        return False

    def notify(self):
        self.PropertiesChanged(AUDIO,self.GetAll(AUDIO),[])
        if self.agent.state in ('idle','error'):
            GLib.timeout_add(100,self.sync_dialer)

    @dbus.service.method(AUDIO,in_signature='u',out_signature='b')
    def SelectMode(self,mode):
        self.agent.update()
        return mode==int(self.agent.state=='active')

    @dbus.service.method(AUDIO,in_signature='b',out_signature='b')
    def MuteMic(self,mute):
        if self.agent.state!='active':return False
        self.agent.Set(self.agent.volume,mute)
        return True

    @dbus.service.method(AUDIO,in_signature='b',out_signature='b')
    def EnableSpeaker(self,enable):
        if self.agent.state=='idle' and enable:
            self.agent.update()
        if self.agent.state!='active':
            if enable:GLib.timeout_add(100,self.sync_dialer)
            return not enable
        ok=self.agent.speaker(enable)
        if not ok:GLib.timeout_add(100,self.sync_dialer)
        return ok

if __name__=='__main__':
    DBusGMainLoop(set_as_default=True)
    loop=GLib.MainLoop()
    system=dbus.SystemBus()
    agent=Agent(dbus.SessionBus())
    agent.settings=callvolume.preferences()
    agent.levels=callvolume.load(agent.settings)
    agent.volume=agent.levels['receiver']
    agent.bridge=callvolume.Bridge(agent)
    agent.audio=Audio(dbus.SessionBus(),agent)
    def changed(iface,props,invalid):
        if iface==MM+'.Call' or (iface==MM+'.Modem.Voice' and 'Calls' in props):
            agent.update()
    system.add_signal_receiver(changed,'PropertiesChanged',PROPS,MM)
    for name in ('CallAdded','CallDeleted'):
        system.add_signal_receiver(agent.update,name,MM+'.Modem.Voice',MM)
    system.add_signal_receiver(agent.update,'StateChanged',MM+'.Call',MM)
    for signal_name in ('InterfacesAdded','InterfacesRemoved'):
        system.add_signal_receiver(agent.update,signal_name,'org.freedesktop.DBus.ObjectManager',MM)
    signal.signal(signal.SIGTERM,lambda *_:loop.quit())
    GLib.timeout_add_seconds(3,agent.update)
    try:
        agent.update()
        loop.run()
    finally:agent.close()
