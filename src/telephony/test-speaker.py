"""Exercise the real CallAudio/ModemManager policy with simulated hardware only."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'voice'))
import route, agent

class Mixer:
    def __init__(self):
        self.v={'Headphone Jack':'off','Voice Call Switch':'off','VA_AIF1_CAP Mixer DEC0':'on',
                'VA DMIC MUX0':'2','VA DMIC MUX1':'2'}
        self.writes=[]
        self.profile='HiFi (Mic1, Speaker)'
        self.hook=lambda key,value:None
        for s in 'LR':
            for k,v in [('Digital PCM Volume','0'),('AMP Enable Switch','off'),('DACPCM Source','3'),
                        ('Analog PCM Volume','3'),('Amplifier Mode','0')]:
                self.v[s+' '+k]=v
            for k,v in [('cd CSPL_ENABLE',1),('cd CSPL_ERRORNO',0),
                        ('cd CAL_SET_STATUS',2),('4fa00 HALO_STATE',9)]:
                self.v[s+' DSP1 Protection '+k]='0x00,0x00,0x00,0x0%d'%v
    def card(self):
        return 49,self.profile,{'Voice Call':7}
    def select(self,name):
        self.profile=name
    def __call__(self,key,value=None):
        if value is None:return self.v[key]
        self.writes.append((key,value))
        self.hook(key,value)
        if key.endswith('Switch'):value='on' if value else 'off'
        if key.startswith('VA DMIC'):value={'ZERO':0,'DMIC1':2}[value]
        if key=='L Amplifier Mode':
            assert all(self.v[s+' Digital PCM Volume']=='0' and self.v[s+' AMP Enable Switch']=='off' for s in 'LR')
            if value=='RCV':self.v['L Analog PCM Volume']='1'
            value={'RCV':1,'SPK':0}[value]
        if key=='L Analog PCM Volume':assert self.v['L Amplifier Mode']=='0'
        self.v[key]=str(value)

class Speaker(unittest.TestCase):
    def setUp(self):
        self.m=Mixer()
        self.calls=[]
        for o,k,v in [(agent,'calls',lambda:self.calls),(agent,'ctl',self.m),(route,'ctl',self.m),
                      (route,'card',self.m.card),(route,'select',self.m.select),(route.time,'sleep',Mock()),
                      (Path,'is_file',Mock(return_value=True)),(Path,'read_text',Mock(return_value='closed')),
                      (agent.GLib,'timeout_add',Mock()),(route,'run',Mock(side_effect=AssertionError('real command')))]:
            p=patch.object(o,k,v)
            p.start()
            self.addCleanup(p.stop)
        a=self.a=agent.Agent.__new__(agent.Agent)
        a.state='idle'
        a.keys=set()
        a.volume=2
        a.muted=False
        a.route=route.Route()
        a.Changed=Mock()
        b=a.audio=self.b=agent.Audio.__new__(agent.Audio)
        b.agent=a
        b.PropertiesChanged=Mock()
    def phase(self,state='active',idx=5):
        self.calls=[(idx,None,2,state)]
        self.a.update()
    def output(self,expected):
        speaker=expected=='speaker'
        self.assertEqual(self.b.Get(agent.AUDIO,'SpeakerState'),int(speaker))
        if self.b.PropertiesChanged.called:
            self.assertEqual(self.b.PropertiesChanged.call_args.args[1]['SpeakerState'],int(speaker))
        self.assertEqual(self.m('L Amplifier Mode'),'1' if expected=='receiver' else '0')
        for s in 'LR':
            on=speaker or (expected=='receiver' and s=='L')
            self.assertEqual(self.m(s+' AMP Enable Switch'),'on' if on else 'off')
            self.assertEqual(self.m(s+' Digital PCM Volume'),'377' if on else '0')
        self.assertEqual(self.m('Voice Call Switch'),'on' if expected else 'off')
        if not expected:
            self.assertTrue(self.m.profile.startswith('HiFi'))
            self.assertEqual(self.m('L Analog PCM Volume'),'3')
    def test_dialer(self):
        self.phase()
        self.output('receiver')
        self.a.Set(4,True)
        self.m.writes.clear()
        self.assertTrue(self.b.EnableSpeaker(True))
        self.output('speaker')
        self.assertEqual(self.m('L Analog PCM Volume'),'3')
        self.assertEqual(self.m('Voice Call Volume'),'4')
        self.assertEqual(self.m('VA DMIC MUX0'),'0')
        self.assertFalse(any(k.startswith('VA ') or k.startswith('Voice Call') for k,v in self.m.writes))
        self.m.writes.clear()
        self.assertTrue(self.b.EnableSpeaker(True))
        self.assertFalse(self.m.writes)
        self.assertTrue(self.b.MuteMic(False))
        self.assertEqual(self.m('VA DMIC MUX1'),'2')
        self.assertTrue(self.b.EnableSpeaker(False))
        self.output('receiver')
        self.assertTrue(self.b.EnableSpeaker(True))
        self.phase('terminated')
        self.output(None)
        self.phase(idx=6)
        self.output('receiver')
    def test_rejected_idle_and_ringing(self):
        for state in ('incoming','waiting','terminated'):
            self.phase(state)
            self.assertFalse(self.b.EnableSpeaker(True))
            self.output(None)
        self.assertFalse(self.m.writes)
    def test_protection(self):
        self.phase()
        self.m.v['R DSP1 Protection cd CSPL_ERRORNO']='0,0,0,1'
        self.assertFalse(self.b.EnableSpeaker(True))
        self.output('receiver')
        self.assertNotIn(('R Digital PCM Volume',377),self.m.writes)
    def test_partial_write(self):
        self.phase()
        def fail(k,v):
            if (k,v)==('R Digital PCM Volume',377):raise RuntimeError('write rejected')
        self.m.hook=fail
        self.assertFalse(self.b.EnableSpeaker(True))
        self.output('receiver')
    def test_fallback_fault(self):
        self.phase()
        for s in 'LR':self.m.v[s+' DSP1 Protection cd CAL_SET_STATUS']='0,0,0,0'
        self.assertFalse(self.b.EnableSpeaker(True))
        self.output(None)
    def test_hangup_during_switch(self):
        self.phase()
        def end(k,v):
            if (k,v)==('R AMP Enable Switch',1):self.calls.clear()
        self.m.hook=end
        self.assertFalse(self.b.EnableSpeaker(True))
        self.assertNotIn(('R Digital PCM Volume',377),self.m.writes)
        self.output(None)
    def test_jack(self):
        self.phase()
        self.assertTrue(self.b.EnableSpeaker(True))
        self.m.v['Headphone Jack']='on'
        self.a.update()
        self.output(None)
    def test_held(self):
        self.phase()
        self.b.MuteMic(True)
        self.assertTrue(self.b.EnableSpeaker(True))
        self.phase('held')
        self.output('receiver')
        self.phase()
        self.output('receiver')
        self.assertEqual(self.m('VA DMIC MUX0'),'0')
    def test_replaced_call(self):
        self.phase()
        self.assertTrue(self.b.EnableSpeaker(True))
        self.phase(idx=9)
        self.output('receiver')
if __name__=='__main__':unittest.main()
