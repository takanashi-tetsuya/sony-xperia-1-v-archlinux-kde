"""Time MM Added -> local SQLite count change. No SMS payload, IDs or numbers."""
import sqlite3, subprocess, time
def counts():
    try:
        with closing(sqlite3.connect('file:/home/xperia/.local/share/spacebar/messages.sqlite?mode=ro',uri=True,timeout=.3)) as db:
            return db.execute('SELECT count(*),max(time) FROM Messages WHERE sentByMe=0').fetchone()
    except sqlite3.Error:
        return (None,None)
def log(*args):
    print('SMS-stage',round(time.monotonic(),2),*args,flush=True)
import dbus
from contextlib import closing
service='org.freedesktop.ModemManager1'
interface=service+'.Modem.Messaging'
manager=dbus.Interface(dbus.SystemBus().get_object(service,'/org/freedesktop/ModemManager1'),'org.freedesktop.DBus.ObjectManager')
path,=[p for p,ifaces in manager.GetManagedObjects(timeout=4).items() if interface in ifaces]
n,_=counts()
log('ready',n)
while True:
    event=subprocess.run(['busctl','--system','--timeout=590','wait',service,str(path),interface,'Added'],capture_output=True)
    if event.returncode:
        log('observer-stopped',event.returncode)
        break
    if not event.stdout.strip().endswith(b'true'):continue
    log('MM-added')
    before=n
    for i in range(80):
        n,stamp=counts()
        if n is not None and n!=before:
            age=round(time.time()-stamp/1000) if isinstance(stamp,int) else None
            log('inbox',n,'smsc-age-sec',age)
            break
        time.sleep(.1)
    else: log('no-inbox-change')
