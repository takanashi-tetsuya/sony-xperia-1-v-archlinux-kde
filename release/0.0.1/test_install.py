"""Offline integration tests. The USB transport and PIN prompts are simulated."""
import os
from pathlib import Path
import secrets
import sys
import tempfile
from unittest import TestCase, main, mock
import install as app


class Offline(TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.tmp = Path(self.folder.name)
        self.kit = Path(os.environ['PDX_KIT']).resolve()
        self.stock = Path(os.environ['PDX_VENDOR']).resolve()
        old = app.BASE
        self.addCleanup(setattr,app,'BASE',old)
        app.BASE = self.kit
        self.spec = app.manifest()

    def test_bad_stock(self):
        for missing in self.spec['inputs']:
            with self.assertRaises(SystemExit):
                app.firmware(self.spec,lambda n: b'' if n==missing else (self.stock/n).read_bytes())

    def test_wrong_device(self):
        phone=app.Installer('adb','fb')
        with mock.patch.object(app,'run',side_effect=['X device','X','usb:1-3','XQ-DQ54']) as run:
            with self.assertRaises(SystemExit):
                phone.android()
            self.assertEqual(run.call_count,4)
        with mock.patch.object(app,'run',return_value='X fastboot usb:1-4'):
            with self.assertRaises(SystemExit):
                phone.wait('X',1)
        for key in ('current-slot','unlocked','slot-successful:a','partition-size:boot_b','partition-size:userdata'):
            props={'current-slot':'a','unlocked':'yes','slot-successful:a':'yes',
                   'partition-size:boot_b':'0x6000000','partition-size:userdata':'0x717daa5000'}
            props[key]='0'
            with mock.patch.object(phone,'wait'),mock.patch.object(phone,'var',side_effect=props.get):
                with self.assertRaises(SystemExit):
                    phone.bootloader('a')

    def test_rebuild(self):
        blobs=app.firmware(self.spec,lambda name:(self.stock/name).read_bytes())
        app.assemble(self.spec,blobs,self.tmp)
        blobs['board']=bytes(len(blobs['board']))
        with self.assertRaises(SystemExit):
            app.assemble(self.spec,blobs,self.tmp)

    def test_same_port_flow(self):
        phone=app.Installer('adb','fb')
        history=[]
        state={'mode':'android','slot':'a'}
        props={'ro.product.model':'XQ-DQ72','ro.build.display.id':'67.2.A.3.178 release-keys',
               'ro.boot.slot_suffix':'_a','ro.build.version.release':'15','ro.boot.verifiedbootstate':'orange',
               'ro.boot.flash.locked':'0','sys.boot_completed':'1'}
        def transport(tool,*args,**kw):
            if tool=='adb':
                if args==('devices',):return 'X device'
                if args[0]=='-d':return {'get-devpath':'usb:1-1','get-serialno':'X'}[args[1]]
                if args[-1]=='battery':return 'level: 81\nhealth: 2\ntemperature: 250'
                if args[-1]=='bootloader':
                    state['mode']='bootloader'
                    return ''
                return props[args[-1]]
            if args[0]=='devices':
                if state['mode']=='android':return ''
                serial = app.RESCUE if state['mode']=='rescue' else 'X'
                return serial+' fastboot usb:1-1'
            if args[2]=='getvar':
                value={'current-slot':state['slot'],'slot-successful:a':'yes','unlocked':'yes',
                       'product':'Sony Xperia 1 V','partition-size:boot_b':'0x6000000',
                       'partition-size:userdata':'0x717daa5000','denial-install':'yes',
                       'partition-type:userdata':'raw','max-download-size':'0x40000000'}[args[3]]
                return args[3]+': '+value
            if args[2]=='flash':
                history.append((state['mode'],args[3],args[4].name))
                return "Writing 'userdata' OKAY"
            if args[2]=='set_active':
                state['slot']=args[3]
            elif args[2]=='reboot':
                state['mode']='bootloader' if len(args)>3 else 'rescue'
            else:
                self.fail('unexpected command')
            return ''
        data=app.payload(self.tmp,False)
        pin='9'+str(secrets.randbelow(10**10)).zfill(10)
        app.assemble(self.spec,app.firmware(self.spec,lambda n:(self.stock/n).read_bytes()),self.tmp)
        with mock.patch.object(app,'run',side_effect=transport),mock.patch.object(sys.stdin,'isatty',return_value=True),mock.patch.object(app.getpass,'getpass',return_value=pin):
            phone.android()
            with mock.patch('builtins.input',return_value='no'),mock.patch.object(app,'set_credential'):
                with self.assertRaises(SystemExit):
                    phone.install(self.tmp,self.spec)
            self.assertEqual(history,[])
            with mock.patch('builtins.input',return_value=app.PHRASE):
                phone.install(self.tmp,self.spec)
        self.assertEqual(history,[('bootloader','boot_b','installer.img'),('rescue','userdata','userdata.img'),
                                  ('bootloader','boot_b','boot.img')])
        with data.open('rb') as f:
            f.seek(app.OFFSET)
            self.assertEqual(f.read(3),b'$6$')


if __name__=='__main__':
    main()
