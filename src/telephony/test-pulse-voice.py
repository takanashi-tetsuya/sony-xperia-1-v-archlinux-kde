"""Run only on an isolated PipeWire server with a synthetic sink."""
import json, os, sys, time
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'voice'))
import callvolume as cv

assert os.environ['PULSE_SERVER']=='unix:'+os.environ['XDG_RUNTIME_DIR']+'/pulse/native'
real=cv.pactl
name='alsa_output.platform-sound.test__Earpiece__sink'
assert all(s['name']=='auto_null' for s in json.loads(real('-f','json','list','sinks')))
mod=real('load-module','module-null-sink','sink_name='+name,'channels=2').decode().strip()
def virtual(*args):
    data=real(*args)
    if args[0]=='-f':
        rows=[s for s in json.loads(data) if s['name']!='auto_null']
        assert len(rows)==1 and rows[0]['name']==name
        # A null sink has no ALSA UCM ports. Simulate only the port name.
        rows[0]['active_port']='[Out] Earpiece'
        return json.dumps(rows)
    return data
cv.pactl=virtual
agent=Mock(state='active',volume=2,silent=False)
bridge=cv.Bridge(agent)
def wait(seconds):
    loop=cv.GLib.MainLoop()
    cv.GLib.timeout_add(int(seconds*1000),loop.quit)
    loop.run()
try:
    wait(.3)
    bridge.start()
    wait(.4)
    assert bridge.index is not None
    agent.output_change.assert_not_called()
    for arg, expected in [('80%',(6,False)),('0%',(6,True)),('25%',(1,False))]:
        real('set-sink-volume',name,arg)
        wait(.4)
        agent.output_change.assert_called_once_with(*expected)
        agent.output_change.reset_mock()
        agent.volume,agent.silent=expected
    bridge.stop()
    real('set-sink-volume',name,'100%')
    wait(.3)
    agent.output_change.assert_not_called()
    print('Pulse subscribe: restore, raise, silence, unmute, teardown OK')
finally:
    bridge.stop()
    real('unload-module',mod)
