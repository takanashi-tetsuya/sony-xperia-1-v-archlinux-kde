import unittest
from unittest.mock import Mock, patch
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'voice'))
import route
import agent

class TestCallRoute(unittest.TestCase):
    def test_mm_object_manager(self):
        m=Mock()
        m.GetManagedObjects.return_value={
            '/org/freedesktop/ModemManager1/Call/8':{route.MM+'.Call':{'Direction':2,'State':4}},
            '/org/freedesktop/ModemManager1/Modem/1':{route.MM+'.Modem':{}}}
        with patch.object(route.dbus,'SystemBus'),patch.object(route.dbus,'Interface',return_value=m):
            self.assertEqual(route.calls(),[(8,None,2,'active')])

    def test_voice_references(self):
        m=Mock()
        m.GetManagedObjects.return_value={'/org/freedesktop/ModemManager1/Modem/0':{
            route.VOICE:{'Calls':['/org/freedesktop/ModemManager1/Call/2']}}}
        vals={'State':3,'StateReason':2,'Direction':1}
        m.Get.side_effect=lambda iface,prop,timeout:vals[prop]
        with patch.object(route.dbus,'SystemBus'),patch.object(route.dbus,'Interface',return_value=m):
            self.assertEqual(route.calls(),[(2,None,1,'incoming')])
            vals.update(State=4)
            self.assertEqual(route.calls(),[(2,None,1,'active')])
            vals.update(State=7)
            self.assertEqual(route.calls(),[(2,None,1,'terminated')])
            m.Get.side_effect=route.dbus.DBusException('gone',name='org.freedesktop.DBus.Error.UnknownObject')
            self.assertEqual(route.calls(),[])

    def test_no_mic_for_ringing_then_teardown(self):
        policy=Mock(state='idle',keys=set(),volume=2)
        policy.route.speaker=False
        policy.publish.side_effect=lambda state:setattr(policy,'state',state)
        policy.close.return_value=True
        for phase in ['incoming','waiting','active','active','terminated']:
            with patch.object(agent,'calls',return_value=[(1,None,1,phase)]):
                agent.Agent.update(policy)
            if phase in ['incoming','waiting']:policy.route.start.assert_not_called()
        policy.route.start.assert_called_once()
        policy.route.adjust.assert_called_once_with(2,False)
        policy.close.assert_called_once()
        self.assertEqual(policy.state,'idle')
if __name__=='__main__':unittest.main()
