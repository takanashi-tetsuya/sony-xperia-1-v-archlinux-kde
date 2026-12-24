"""Bounded non-roaming test, no persistent connection or default route."""
import sys, signal, re, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'sony-radio'))
import cellular as c
from cellular import d, NM, ROOT, DEV, AC, prop, iface, run, check
import subprocess as sp
def stop(*args):raise InterruptedError
def devprop(p,k):return prop(NM,p,DEV,k)
def state(p):
    state,reason=devprop(p,'StateReason')
    return int(state),int(reason)

def test():
    c.bus=d.SystemBus()
    modem,sim,cfg=c.identity()
    nm=iface(NM,ROOT,NM)
    devs=[p for p in nm.GetDevices(timeout=4) if devprop(p,'DeviceType')==8 and devprop(p,'Udi')==modem]
    check(len(devs)==1,'NM modem unavailable')
    dev=devs[0]
    check(devprop(dev,'State')==30,'NM not disconnected')
    print('SIM1 home and carrier verified, NM standby')
    ims=run('/usr/lib/modules/'+__import__('os').uname().release+'/libexec/xperia-imsa')
    check('IMS registration: 2' in ims and 'IMS voice: 2' in ims,'IMS not ready')
    baseline=run('ip','-4','route','show','default')
    # Volatile profile and bind-activation guarantee teardown if the observer exits.
    opts=d.Dictionary({'persist':'volatile','bind-activation':'dbus-client'},signature='sv')
    active=None
    try:
        _,active,_=nm.AddAndActivateConnection2(c.settings(sim,cfg,True),dev,d.ObjectPath('/'),opts,timeout=9)
        last=None
        for i in range(80):
            now=state(dev)
            if now!=last:print('NM state/reason',*now);last=now
            if now[0]==100:break
            if prop(NM,active,AC,'State') in (3,4) or now[0]==120:break
            time.sleep(.35)
        check(devprop(dev,'State')==100,'activation failed')
        link=str(devprop(dev,'IpInterface'))
        check(re.fullmatch(r'(?:rmnet|qmap|wwan)[A-Za-z0-9_.-]{0,12}',link) and link not in ('rmnet_ims0','rmnet_ipa0'),'wrong data link')
        check(run('ip','-4','route','show','default')==baseline,'default route changed')
        check(prop(c.MM,modem,c.MODEM+'.Modem3gpp','RegistrationState')==1,'home check failed')
        print('connected',link,'default route unchanged')
        before=[int(Path('/sys/class/net',link,'statistics',x+'_bytes').read_text()) for x in ('rx','tx')]
        # Only a bound socket can select this temporary host route.
        route=['1.1.1.1/32','dev',link,'table','16923']
        rule=['pref','16923','oif',link,'to','1.1.1.1/32','lookup','16923']
        check('16923:' not in run('ip','-4','rule'),'policy in use')
        run('ip','-4','route','add',*route)
        try:
            run('ip','-4','rule','add',*rule)
            try:
                r=sp.run(['curl','-q','-4','-s','--noproxy','*','--interface','if!'+link,
                        '--resolve','one.one.one.one:443:1.1.1.1','--max-time','8','--connect-timeout','5',
                        '--max-filesize','16384','-I','-o','/dev/null','-w','%{http_code}','https://one.one.one.one/'],
                         capture_output=True,text=True,timeout=10)
                after=[int(Path('/sys/class/net',link,'statistics',x+'_bytes').read_text()) for x in ('rx','tx')]
                dif=[a-b for a,b in zip(after,before)]
                print('HTTPS',r.returncode,r.stdout[:3],'RX/TX',*dif)
                check(r.returncode==0 and r.stdout.startswith(('2','3')) and min(dif)>0,'HTTPS not confirmed')
            finally:run('ip','-4','rule','del',*rule)
        finally:run('ip','-4','route','del',*route)
    finally:
        if active:
            try:nm.DeactivateConnection(active,timeout=6)
            except d.DBusException:pass
            for _ in range(35):
                if devprop(dev,'State')==30:break
                time.sleep(.3)
        print('end state',*state(dev),'baseline default',baseline==run('ip','-4','route','show','default'))

if __name__=='__main__':
    signal.signal(signal.SIGTERM,stop)
    try:test()
    except d.DBusException as e:print('D-Bus',e.get_dbus_name());sys.exit(1)
    except Exception as e:print('Stopped',str(e) if type(e) is ValueError else type(e).__name__);sys.exit(1)
