"""Merge the packaged WirePlumber config using the host 0.5 parser, without starting audio."""
from pathlib import Path
import ctypes as c, subprocess, tempfile, os, sys, re

build=Path(__file__).resolve().parents[2]/'build'
tree=build/sys.argv[1]/'tree'/'7.3.7-pdx234-p0'
installer=(tree/'libexec/install-limit').read_text()
standalone='Environment=WIREPLUMBER_CONFIG_DIR=' in installer
if standalone:
    assert '/usr/lib/modules/%v/voice-policy/wireplumber' in installer
else:
    assert 'Environment=XDG_CONFIG_DIRS=/usr/lib/modules/%v/voice-policy:/etc/xdg' in installer
with tempfile.TemporaryDirectory() as td:
    config=Path(td)/'wireplumber'
    config.mkdir()
    pkg,=(build/'payload').glob('wireplumber-*.pkg.tar.xz')
    (config/'wireplumber.conf').write_bytes(subprocess.check_output(
        ['tar','xOf',str(pkg),'usr/share/wireplumber/wireplumber.conf']))
    # Keep the user's configuration out of this test.
    os.environ.update(XDG_CONFIG_HOME=td,XDG_CONFIG_DIRS=str(tree/'voice-policy'),
                      XDG_DATA_DIRS=td,HOME=td)
    os.environ.pop('WIREPLUMBER_CONFIG_DIR',None)
    if standalone:
        policy=tree/'voice-policy/wireplumber'
        assert (policy/'wireplumber.conf').readlink()==Path('/usr/share/wireplumber/wireplumber.conf')
        sub=config/'wireplumber.conf.d'
        sub.mkdir()
        for f in (policy/'wireplumber.conf.d').glob('*.conf'):
            if f.is_symlink():
                assert f.name=='alsa-vm.conf'
                (sub/f.name).write_bytes(subprocess.check_output(['tar','xOf',str(pkg),str(f.readlink()).lstrip('/')]))
            else:
                (sub/f.name).write_bytes(f.read_bytes())
        os.environ['WIREPLUMBER_CONFIG_DIR']=str(Path(td)/'empty')+':'+str(config)
    lib=c.CDLL('libwireplumber-0.5.so.0')
    def bind(name,ret,*args):
        func=getattr(lib,name)
        func.argtypes=args
        func.restype=ret
        return func
    ptr=c.c_void_p
    string=c.c_char_p
    bind('wp_init',None,c.c_int)(0)
    conf=bind('wp_conf_new_open',ptr,string,ptr,ptr)(b'wireplumber.conf',None,None)
    assert conf
    sec=bind('wp_conf_get_section',ptr,ptr,string)(conf,b'wireplumber.profiles')
    assert sec
    raw=bind('wp_spa_json_to_string',string,ptr)(sec).decode()
    main=re.search(r'"?main"?\s*[:=]\s*\{([^}]*)\}',raw)[1]
    for feature,value in [('support.modem-manager','disabled'),
                          ('hooks.device.profile.find-voice-call','disabled'),
                          ('hardware.audio','required'),('policy.standard','required')]:
        assert re.search(re.escape(feature)+r'"?\s*[:=]\s*"?'+value,main),main
    if standalone:
        rules=bind('wp_conf_get_section',ptr,ptr,string)(conf,b'monitor.alsa.rules')
        assert rules
        data=bind('wp_spa_json_to_string',string,ptr)(rules).decode()
        assert all(x in data for x in ('xperia.policy','api.alsa.soft-mixer','api.alsa.use-ucm','pdx234'))
        assert 'OnePlus' not in data
        for key in ('monitor.bluez.seat-monitoring','monitor.camera.seat-monitoring'):
            assert key in main
    print('WirePlumber config OK:',pkg.name,'custom voice policy, standard media retained')
