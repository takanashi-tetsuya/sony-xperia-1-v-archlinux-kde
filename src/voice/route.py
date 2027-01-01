"""Voice policy. The modem and DSP exchange speech directly."""
import json, os, subprocess as sp, time
from pathlib import Path
import dbus

def run(*args):
    return sp.check_output(args,text=True,timeout=6)

def check(ok,message):
    if not ok:raise RuntimeError(message)

def ctl(name,value=None):
    spec=('iface=CARD,' if name=='Headphone Jack' else '')+"name='"+name+"'"
    if value is not None:
        run('amixer','-c','0','-q','cset',spec,str(value))
    else:
        return run('amixer','-c','0','cget',spec).split(': values=')[1].splitlines()[0].strip()

def card():
    check(Path('/proc/asound/card0/id').read_text().strip()=='XperiaPDX234','wrong card')
    for o in json.loads(run('pw-dump')):
        if o['type']!='PipeWire:Interface:Device':continue
        props=o['info']['props']
        if str(props.get('api.alsa.card'))!='0' or props.get('device.api')!='alsa':continue
        p=o['info']['params']
        return o['id'],p['Profile'][0]['name'],{r['name']:r['index'] for r in p['EnumProfile']}
    raise RuntimeError('Xperia not found in PipeWire')

def select(name):
    ident,current,profiles=card()
    if name==current:return
    run('pw-cli','set-param',str(ident),'Profile','{ index: %d, save: false }'%profiles[name])
    for _ in range(18):
        time.sleep(.12)
        if card()[1]==name:return
    raise RuntimeError('profile switch timeout')

MM='org.freedesktop.ModemManager1'
VOICE=MM+'.Modem.Voice'
CALL=MM+'.Call'
PROPS='org.freedesktop.DBus.Properties'
STATES={1:'dialing',2:'alerting',3:'incoming',4:'active',5:'held',6:'waiting',7:'terminated'}

def call_states():
    """MM exports separate Call objects referenced by Modem.Voice.Calls."""
    bus=dbus.SystemBus()
    root=bus.get_object(MM,'/org/freedesktop/ModemManager1',introspect=False)
    objects=dbus.Interface(root,'org.freedesktop.DBus.ObjectManager').GetManagedObjects(timeout=2)
    paths={p for p,ifs in objects.items() if CALL in ifs}
    for ifs in objects.values():
        paths.update(ifs.get(VOICE,{}).get('Calls',()))
    for path in sorted(paths):
        call=objects.get(path,{}).get(CALL)
        if call is None:
            props=dbus.Interface(bus.get_object(MM,path,introspect=False),PROPS)
            try:
                # Request only the state tuple, never the other party's number.
                call={k:props.Get(CALL,k,timeout=2) for k in ('Direction','StateReason','State')}
            except dbus.DBusException as exc:
                if exc.get_dbus_name() in ('org.freedesktop.DBus.Error.UnknownObject',
                                            'org.freedesktop.DBus.Error.UnknownMethod',
                                            'org.freedesktop.DBus.Error.UnknownInterface'):
                    continue  # removed during enumeration
                raise
        yield int(path.rsplit('/',1)[1]),int(call.get('Direction',0)),int(call.get('State',0)),int(call.get('StateReason',0))

def calls():
    return [(idx,None,direction,STATES.get(state,'unknown')) for idx,direction,state,_ in call_states()]

def status():
    print('card',card(),flush=True)
    for key in ('Voice Call Switch','Voice Call UCM Switch','Voice Call Volume','Headphone Jack',
                'L Digital PCM Volume','R Digital PCM Volume','L AMP Enable Switch','R AMP Enable Switch',
                'L Analog PCM Volume','L Amplifier Mode','L DACPCM Source','VA_AIF1_CAP Mixer DEC0','VA DMIC MUX0','VA DMIC MUX1'):
        try:print(key,ctl(key))
        except Exception:print(key,'unavailable')
    print('call states',[str(c[3]) for c in calls()])

class Route:
    # VCPM CAL_KEYS reconfiguration can interrupt speech. Select the tested
    # maximum once before starting the graph, with both amplifiers muted.
    CALL_DSP=7
    CALL_PCM=377
    ATTENUATION_DB=(30,24,18,12,9,6,3,0)

    @classmethod
    def pcm(cls,level):
        check(0 <= level <= 7,'invalid volume')
        return cls.CALL_PCM - 4*cls.ATTENUATION_DB[level]

    def __init__(self):
        self.previous=None
        self.gain=None
        self.speaker=False
        self.ready=False

    def _quiet(self):
        # Attempt both sides even if the first control fails.
        self.speaker=False
        self.ready=False
        errors=[]
        for control in ('Digital PCM Volume','AMP Enable Switch'):
            for side in 'LR':
                try:ctl(side+' '+control,0)
                except (RuntimeError,OSError,sp.SubprocessError,IndexError,ValueError) as exc:
                    errors.append(exc)
        if errors:raise RuntimeError('output shutdown failed') from errors[0]
        for side in 'LR':
            check(ctl(side+' Digital PCM Volume')=='0' and
                  ctl(side+' AMP Enable Switch')=='off','amplifier not quiet')

    @staticmethod
    def _protect(side):
        check(ctl(side+' DACPCM Source')=='3',side+' DSP source')
        for field,expected in (('cd CSPL_ENABLE',1),('cd CSPL_ERRORNO',0),
                               ('cd CAL_SET_STATUS',2),('4fa00 HALO_STATE',9)):
            data=bytes(int(v,0) for v in ctl(side+' DSP1 Protection '+field).split(','))
            check(len(data)==4 and int.from_bytes(data,'big')==expected,side+' '+field)

    def _outputs(self,speaker):
        check(ctl('L Amplifier Mode')==('0' if speaker else '1'),'left mode')
        check(ctl('L AMP Enable Switch')=='on','left disabled')
        check(ctl('R AMP Enable Switch')==('on' if speaker else 'off'),'right mode')
        if speaker:
            check(ctl('R Amplifier Mode')=='0','right not speaker')
        else:
            check(ctl('R Digital PCM Volume')=='0','unexpected right channel')

    def _enable(self,speaker):
        for side in ('LR' if speaker else 'L'):
            ctl(side+' AMP Enable Switch',1)
        time.sleep(.25)
        self._outputs(speaker)
        for side in ('LR' if speaker else 'L'):
            self._protect(side)
        check(ctl('Headphone Jack')=='off','wired route')

    def _unmute(self,speaker,level):
        target = self.pcm(level)
        check(Path('/run/pdx234-speaker-ready').is_file(),'speaker calibration lost')
        check(ctl('Voice Call Switch')=='on' and ctl('Headphone Jack')=='off','output changed')
        check(ctl('Voice Call Volume')==str(self.CALL_DSP),'unexpected DSP level')
        for side in ('LR' if speaker else 'L'):
            ctl(side+' Digital PCM Volume',target)
        for side in ('LR' if speaker else 'L'):
            check(ctl(side+' Digital PCM Volume')==str(target),'output gain')

    def playback(self, level, silent, was_silent):
        """Change downlink only. Leave the microphone and amplifier gain alone."""
        check(self.ready and ctl('Voice Call Switch') == 'on', 'inactive DSP')
        check(ctl('Headphone Jack') == 'off', 'wired route')
        self._outputs(self.speaker)
        if silent:
            for side in 'LR':
                ctl(side+' Digital PCM Volume', 0)
                check(ctl(side+' Digital PCM Volume') == '0', 'mute failed')
        else:
            if was_silent:
                for side in ('LR' if self.speaker else 'L'):
                    self._protect(side)
            self._unmute(self.speaker,level)

    def _switch(self,speaker,live,audible,level):
        # Keep the DSP graph and VA muxes intact during route changes.
        self._quiet()
        check(ctl('Voice Call Switch')=='on' and ctl('Headphone Jack')=='off','output lost')
        if speaker:
            check(0<=self.gain<=3 and 0<=int(ctl('R Analog PCM Volume'))<=3,'speaker gain')
            check(ctl('R Amplifier Mode')=='0' and ctl('R DACPCM Source')=='3','right DSP')
            ctl('L Amplifier Mode','SPK')
            ctl('L Analog PCM Volume',self.gain)
            check(int(ctl('L Analog PCM Volume'))==self.gain,'speaker gain readback')
        else:
            ctl('L Amplifier Mode','RCV')
        self._enable(speaker)
        check(live(),'call changed')
        if audible:self._unmute(speaker,level)
        check(ctl('Headphone Jack')=='off' and live(),'output changed')
        self.speaker=speaker
        self.ready=True

    def set_speaker(self,speaker,live,*,level,receiver_level,audible=True):
        check(self.ready and self.previous and self.gain is not None,'inactive')
        try:
            check(ctl('Voice Call Switch')=='on' and live(),'inactive DSP')
            check(ctl('Headphone Jack')=='off','wired route')
            if speaker==self.speaker:
                self._outputs(speaker)
                return
            self._switch(speaker,live,audible,level)
        except Exception:
            # Never leave a failed switch in loudspeaker mode. Restore the
            # receiver only after a fresh protection and call check.
            self.ready=False
            try:
                if speaker and live() and ctl('Headphone Jack')=='off':
                    self._switch(False,live,audible,receiver_level)
            finally:
                if not self.ready:self.stop()
            raise

    def start(self):
        check(Path('/run/pdx234-speaker-ready').is_file(),'speaker calibration')
        check(ctl('Headphone Jack')=='off' and ctl('Voice Call Switch')=='off','occupied')
        _,current,profiles=card()
        check(current.startswith('HiFi'),'media profile required')
        candidates=[n for n in profiles if n=='Voice Call']
        check(len(candidates)==1,'no unique voice profile')
        self.previous=current
        select(candidates[0])
        check(ctl('L Digital PCM Volume')==ctl('R Digital PCM Volume')=='0','mute failed')
        check(ctl('VA_AIF1_CAP Mixer DEC0')=='on','DEC0 inactive')
        check(ctl('L DACPCM Source')=='3','protection path')
        check(ctl('L Amplifier Mode')=='0','receiver already claimed')
        self.gain=int(ctl('L Analog PCM Volume'))
        ctl('L Amplifier Mode','RCV')
        check(ctl('L Amplifier Mode')=='1','receiver mode')
        check(all(ctl(side+' AMP Enable Switch')=='off' for side in 'LR'),'amp still active')
        ctl('Voice Call Volume',self.CALL_DSP)
        check(ctl('Voice Call Volume')==str(self.CALL_DSP),'DSP level')
        for _ in range(16):
            if all(Path('/proc/asound/card0',p,'sub0/status').read_text().strip()=='closed'
                   for p in ('pcm0p','pcm2c')):break
            time.sleep(.15)
        ctl('Voice Call Switch',1)
        check(ctl('Voice Call Switch')=='on','DSP not active')
        time.sleep(.25)
        self._enable(False)
        self.speaker=False
        self.ready=True

    def adjust(self,level,muted,audible=True):
        check(self.previous and ctl('Voice Call Switch')=='on','inactive')
        check(0<=level<=7,'invalid volume')
        self._outputs(self.speaker)
        for i in (0,1):
            key='VA DMIC MUX'+str(i)
            want='0' if muted else '2'
            if ctl(key)!=want:ctl(key,'ZERO' if muted else 'DMIC1')
            check(ctl(key)==want,'mic routing')
        if audible:self._unmute(self.speaker,level)

    def stop(self):
        if not self.previous:return
        # Shut down both physical outputs even if PipeWire is unavailable.
        armed=self.gain is not None
        if armed:
            try:self._quiet()
            finally:ctl('Voice Call Switch',0)
            self.speaker=False
            ctl('L Amplifier Mode','SPK')
            ctl('L Analog PCM Volume',self.gain)
            check(int(ctl('L Analog PCM Volume'))==self.gain,'media gain')
            self.gain=None
        if card()[1].startswith('Voice'):
            if not armed:
                self._quiet()
                ctl('Voice Call Switch',0)
            select(self.previous)
        check(ctl('Voice Call Switch')=='off','DSP still active')
        self.previous=None
