"""Post generic notifications only. No caller ID, message contents or automatic answering."""
from gi.repository import GLib
import dbus
from pathlib import Path
import sys, subprocess
from dbus.mainloop.glib import DBusGMainLoop
DBusGMainLoop(set_as_default=True)
system=dbus.SystemBus()
session=dbus.SessionBus()
api=dbus.Interface(session.get_object('org.freedesktop.Notifications',
    '/org/freedesktop/Notifications',introspect=False,follow_name_owner_changes=True),
    'org.freedesktop.Notifications')
alert=0
ringing=False

def calls(interface,changes,invalidated):
    global alert,ringing
    if interface!='org.dmail.Voice1' or 'Calls' not in changes:return
    active=any(r[3] in ('incoming','waiting') for r in changes['Calls'])
    if active==ringing:return
    ringing=active
    try:
        if ringing:
            alert=api.Notify('Xperia',0,'call-start','有來電','點按開啟 Xperia 電話',['default','開啟電話'],
                             {'urgency':dbus.Byte(2)},30000,signature='susssasa{sv}i',timeout=2)
        elif alert:
            api.CloseNotification(dbus.UInt32(alert),timeout=2)
            alert=0
    except dbus.DBusException:pass

def open_phone(identifier, action):
    global alert
    if not ringing or not alert or identifier != alert or action != 'default':return
    alert=0
    # No number or operation is supplied. The user must explicitly answer.
    proc=subprocess.Popen([sys.executable,'-IB',str(Path(__file__).with_name('main.py')),'dial'])
    GLib.child_watch_add(GLib.PRIORITY_DEFAULT,proc.pid,lambda pid,status:setattr(proc,'returncode',status))

def sms(*args):
    try:api.Notify('Xperia',0,'mail-message-new','收到簡訊','請開啟 Xperia 簡訊查看',[],
                   {},5000,signature='susssasa{sv}i',timeout=2)
    except dbus.DBusException:pass

session.add_signal_receiver(open_phone,'ActionInvoked','org.freedesktop.Notifications',
    'org.freedesktop.Notifications','/org/freedesktop/Notifications')
system.add_signal_receiver(calls,'PropertiesChanged','org.freedesktop.DBus.Properties','org.dmail','/org/dmail')
system.add_signal_receiver(sms,'MessageReceived','org.dmail.Messages1','org.dmail','/org/dmail')
GLib.MainLoop().run()
