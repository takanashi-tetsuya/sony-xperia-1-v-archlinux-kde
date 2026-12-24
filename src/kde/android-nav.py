#!/usr/bin/python3
"""Session-only bridge. Fixed Android Back event. No input monitoring."""
import os,sys,time,subprocess as sp
from pathlib import Path
import dbus,dbus.service,dbus.mainloop.glib
from gi.repository import GLib,Gio
dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
bus=dbus.SessionBus()
svc='org.xperia.Android'
kw='org.kde.KWin'
here=Path(__file__).resolve().parent
def iface(dest,path,name):
    return dbus.Interface(bus.get_object(dest,path,introspect=False),name)
def install(name):
    api=iface(kw,'/Scripting','org.kde.kwin.Scripting')
    tag='xperia-'+name
    if api.isScriptLoaded(tag):
        api.unloadScript(tag)
        time.sleep(0.08)
    num=api.loadScript(str(here/(name+'.js')),tag)
    if num<0:raise RuntimeError('script load failed')
    iface(kw,'/Scripting/Script'+str(num),'org.kde.kwin.Script').run(timeout=3)
def forwarded(pid,sender):
    if not pid or sender!=bus.get_name_owner(kw):return False
    try:return os.path.samefile('/proc/%d/exe'%pid,'/usr/bin/droidloom-wayland')
    except OSError:return False
def launch():
    sp.Popen(['/usr/bin/droidloomctl','launch','com.android.settings'],stdin=sp.DEVNULL,stdout=sp.DEVNULL)
class Bridge(dbus.service.Object):
    last=0
    focus=0
    generation=0
    @dbus.service.method(svc,in_signature='i',out_signature='b',sender_keyword='sender')
    def Focus(self,pid,sender=None):
        if sender!=bus.get_name_owner(kw):return False
        self.focus=int(pid) if forwarded(pid,sender) else 0
        self.editor()
        return bool(self.focus)
    # Droidloom starts and updates its editor in quick succession. Request
    # a missing panel once per focus change, never on a user hide event.
    def editor(self,*args):
        self.generation+=1
        if self.focus:
            GLib.timeout_add(380,self.show_if_needed,self.generation)
    def show_if_needed(self,generation):
        if generation!=self.generation or not self.focus:return False
        try:
            if not forwarded(self.focus,bus.get_name_owner(kw)):return False
            path='/VirtualKeyboard'
            vk='org.kde.kwin.VirtualKeyboard'
            state=iface(kw,path,'org.freedesktop.DBus.Properties').GetAll(vk,timeout=1)
            if state['active'] and not state['visible'] and state['activeClientSupportsTextInput'] and state['mode']:
                keyboard=iface(kw,path,vk)
                if keyboard.willShowOnActive(timeout=1):
                    keyboard.forceActivate(timeout=1)
                    print('XperiaNavigation requested keyboard',flush=True)
        except (dbus.DBusException,KeyError) as error:
            print('XperiaNavigation keyboard unavailable',str(error)[:128],flush=True)
        return False
    @dbus.service.method(svc,in_signature='i',out_signature='b',sender_keyword='sender')
    def IsAndroid(self,pid,sender=None):
        result=forwarded(pid,sender)
        return result
    @dbus.service.method(svc,in_signature='i',out_signature='',sender_keyword='sender')
    def Back(self,pid,sender=None):
        now=time.monotonic()
        if now-self.last<0.3 or not forwarded(pid,sender):return
        self.last=now
        try:
            r=sp.run(['/usr/bin/adb','-s','10.177.0.2:5555','shell','input','keyevent','KEYCODE_BACK'],
                     timeout=2,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
            print('XperiaNavigation back',r.returncode,flush=True)
        except (OSError,sp.TimeoutExpired):print('XperiaNavigation back failed',flush=True)
    @dbus.service.method(svc,in_signature='',out_signature='',sender_keyword='sender')
    def StartSettings(self,sender=None):
        if sender==bus.get_name_owner(kw):launch()
# Keep one entry for Settings. Only the auto-generated Android user 0
# launcher is hidden. Other applications, icons and launch links are untouched.
def settings_icon(fields):
    import re,tempfile
    icon=next((s[5:] for s in fields if s.startswith('Icon=')), '')
    if not icon or icon=='preferences-system':return
    if not re.fullmatch(r'[a-zA-Z0-9_.-]+',icon):
        asset=Path(icon)
        if not (asset.is_absolute() and asset.resolve().is_relative_to(Path.home())
                and asset.is_file() and asset.suffix.lower() in ('.png','.svg','.webp')
                and re.fullmatch(r'[/a-zA-Z0-9_. -]+',icon)):return
    target=apps/'org.xperia.Android.desktop'
    mark='X-Xperia-Droidloom-Settings=true'
    if target.is_symlink():return
    if target.exists() and mark not in target.read_text().splitlines():return
    source=here.parent/'plasma-data/applications/org.xperia.Android.desktop'
    text=source.read_text().replace('Icon=preferences-system','Icon='+icon)+mark+'\n'
    if target.is_file() and target.read_text()==text:return
    with tempfile.NamedTemporaryFile(mode='w',dir=apps,delete=False) as f:
        f.write(text)
        os.fchmod(f.fileno(),0o644)
    os.replace(f.name,target)
    print('XperiaNavigation using Android Settings icon',flush=True)

def menu(*args):
    for p in apps.glob("droidloom-*.desktop"):
        try:
            if p.is_symlink() or not p.is_file() or p.stat().st_uid!=os.getuid() or p.stat().st_size>65536:continue
            data=p.read_text()
            fields=data.splitlines()
            if not all(k in fields for k in ("X-Droidloom-Managed=true","X-Droidloom-Package=com.android.settings","X-Droidloom-User=0")):continue
            settings_icon(fields)
            if "NoDisplay=true" in fields:continue
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w',dir=apps,delete=False) as f:
                f.write(data.rstrip()+"\nNoDisplay=true\n")
                os.fchmod(f.fileno(),0o644)
            os.replace(f.name,p)
            print('XperiaNavigation deduplicated Settings',flush=True)
        except (UnicodeError,OSError):continue
    return False
def menu_event(m,file,other,event):
    if any(f and f.get_basename().startswith('droidloom-') for f in (file,other)):
        GLib.timeout_add(400,menu)
def kwin(owner):
    bridge.focus=0
    if owner:
        try:install('edges');print('XperiaNavigation loaded',flush=True)
        except Exception as err:
            print('XperiaNavigation load error',str(err)[:160],flush=True)
            GLib.timeout_add_seconds(5,reload_edges)
def reload_edges():
    if bus.name_has_owner(kw):kwin(True)
    return False
if sys.argv[1:]==['settings']:
    try:
        if not bus.name_has_owner(svc):raise RuntimeError
        install('restore')
    except Exception as err:
        print("XperiaNavigation launcher error",str(err)[:160],flush=True); launch()
elif sys.argv[1:]==['serve']:
    name=dbus.service.BusName(svc,bus,do_not_queue=True)
    bridge=Bridge(bus,'/Android')
    apps=Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'applications'
    apps.mkdir(parents=True,exist_ok=True)
    monitor=Gio.File.new_for_path(str(apps)).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES,None)
    monitor.connect("changed",menu_event)
    menu()
    bus.add_signal_receiver(bridge.editor,signal_name='activeChanged',dbus_interface='org.kde.kwin.VirtualKeyboard',bus_name=kw,path='/VirtualKeyboard')
    bus.watch_name_owner(kw,kwin)
    GLib.MainLoop().run()
else:sys.exit(64)
