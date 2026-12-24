"""Local test image only. No recording, phone number, sample dump or volume changes."""
import json
import runpy
from pathlib import Path
import re
import subprocess as sp
import sys
import time

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here/'mobile'))
from route import calls, card, check, ctl, run, select

def service(name, user=False):
    result = sp.run(['systemctl', *(['--user'] if user else []), 'is-active', name],
                    text=True, stdout=sp.PIPE, timeout=4)
    print(name, result.stdout.strip())
    return result.returncode == 0

def objects(kind):
    return json.loads(run('pactl','-f','json','list',kind))

def idle():
    check(not calls() and ctl('Voice Call Switch') == 'off', 'call in progress')
    check(ctl('Headphone Jack')=='off','headphones present')
    check(not objects('sink-inputs') and not objects('source-outputs'), 'stream in use')
    check(card()[1].startswith('HiFi') and 'Speaker' in card()[1], 'not internal HiFi')
    check(service('pdx234-audio') and Path('/run/pdx234-speaker-ready').is_file(), 'speaker not ready')
    check(service('pdx234-speaker-limit',True), 'limiter unavailable')

def audio():
    for name in ['pdx234-audio','alsa-restore','adsprpcd_audiopd','fastrpc-dsp-partition']:
        service(name)
    for name in ['pipewire','pipewire-pulse','wireplumber','pdx234-speaker-limit']:
        service(name, True)
    print('ready',Path('/run/pdx234-speaker-ready').is_file(),
          'Speaker EQ available',Path('/run/pdx234-speaker-eq.so').is_file())
    ucm=Path('/usr/share/alsa/ucm2')
    for name in ['conf.d/sm8550/Xperia-PDX234.conf','Qualcomm/sm8550/Xperia-PDX234/HiFi.conf','Qualcomm/sm8550/Xperia-PDX234/VoiceCall.conf']:
        f=ucm/name
        print('UCM',f.name,'image',f.samefile(here.parent/'pdx234-ucm'/f.name))
    print('native policy', 'WIREPLUMBER_CONFIG_DIR=' in run('systemctl','--user','show','wireplumber','-p','Environment'))
    ident,profile,profiles=card()
    print('active',profile,'profiles',sorted(profiles))
    o=next(o for o in json.loads(run('pw-dump')) if o['id']==ident)
    props=o['info']['props']
    for key in ('device.name','api.alsa.card.name','api.alsa.soft-mixer','api.alsa.use-ucm','xperia.policy'):
        print(key,props.get(key))
    print('jack',ctl('Headphone Jack'),'call',ctl('Voice Call Switch'),
          'DMIC',ctl('VA DMIC MUX0'),ctl('VA DMIC MUX1'))
    for k in ['sinks','sources']:
        for node in objects(k):
            if not node['name'].startswith('alsa_') or '.platform-sound' not in node['name']:continue
            print(k,node['name'],node['state'],node['sample_specification'],
                  'muted',node['mute'],'peak volume',max(i['value'] for i in node['volume'].values()))
    for side in 'LR':
        print(side,'gain',ctl(side+' Digital PCM Volume'),'AMP',ctl(side+' AMP Enable Switch'))
    # Verify matching against the actual port schema without applying a gain change.
    corrections=runpy.run_path(str(here/'speaker-limit'))['corrections']
    for node in objects('sinks'):
        if not node['name'].startswith('alsa_output.platform-sound') or 'Speaker' not in node['name']:continue
        node['volume']={'front-left':{'value':72090},'front-right':{'value':36045}}
        print('speaker ceiling dry-run',list(corrections([node]))==[[node['name'],'65536','32768']])
    print('calls',len(calls()),'streams',len(objects('sink-inputs')),len(objects('source-outputs')))

def wait_idle():
    # UCM profile changes can briefly trigger a desktop event stream.
    # Never disconnect clients. Require two consecutive idle observations.
    limit=time.monotonic()+4
    stable=0
    while time.monotonic()<limit:
        check(not calls() and ctl('Voice Call Switch')=='off' and ctl('Headphone Jack')=='off','call or jack')
        busy=(len(objects('sink-inputs')),len(objects('source-outputs')))
        if any(busy):
            print('waiting for streams',*busy)
            stable=0
        else:
            stable+=1
            if stable>=2:return
        time.sleep(.2)
    raise RuntimeError('audio clients busy')


def profiles():
    idle()
    old=card()[1]
    check(re.search('Mic[123]',old),'unexpected HiFi')
    try:
        for num,expected in ((1,('4','2')),(2,('6','2')),(3,('2','2'))):
            wait_idle()
            name=re.sub('Mic[123]',f'Mic{num}',old)
            select(name)
            time.sleep(.4)
            actual=ctl('VA DMIC MUX0'),ctl('VA DMIC MUX1')
            print('selected',name,'mux',*actual)
            sources=[o for o in objects('sources') if o['name'].startswith('alsa_input.platform-sound') and f'Mic{num}' in o['name']]
            check(len(sources)==1 and '2ch 48000Hz' in sources[0]['sample_specification'],'source')
            print('source',sources[0]['sample_specification'])
            check(actual==expected and ctl('Voice Call Switch')=='off','incorrect controls')
    finally:
        if not calls() and card()[1].startswith('HiFi'):
            select(old)
            print('profile restored',card()[1]==old)

def silence():
    idle()
    sink,=[o for o in objects('sinks') if o['name'].startswith('alsa_output.platform-sound') and 'Speaker' in o['name']]
    check(max(v['value'] for v in sink['volume'].values())<=65536,'software gain')
    # Only digital silence, streamed at real time by the PipeWire-Pulse sink.
    with sp.Popen(['pacat','--playback','--device='+sink['name'],'--raw','--format=s16le',
                   '--rate=48000','--channels=2','--latency-msec=80'],
                   stdin=sp.PIPE) as player:
        try:
            with player.stdin:
                player.stdin.write(bytes(96000))
                player.stdin.flush()
                params=Path('/proc/asound/card0/pcm0p/sub0/hw_params').read_text()
                print('playback',params.replace('\n',' '))
                check('rate: 48000' in params and 'channels: 2' in params,'PCM format')
                for side in 'LR':
                    for field,value in [('cd CSPL_ENABLE',1),('cd CSPL_ERRORNO',0),('cd CAL_SET_STATUS',2),('4fa00 HALO_STATE',9)]:
                        data=bytes(int(v,0) for v in ctl(side+' DSP1 Protection '+field).split(','))
                        check(int.from_bytes(data,'big')==value,side+' '+field)
                    print(side,'protection OK')
                player.stdin.write(bytes(96000))
            check(player.wait(timeout=6)==0,'silence drain')
        finally:
            if player.poll() is None:player.kill()
    print('silence complete')
if __name__=='__main__':
    {'sound-check':audio,'sound-profiles':profiles,'sound-silence':silence}[sys.argv[1]]()
