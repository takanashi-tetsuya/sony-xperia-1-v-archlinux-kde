"""Offscreen Qt regression for delayed NetworkManager property notifications."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import tarfile


def run(base, path):
    source = Path(sys.argv[1]) if len(sys.argv)>1 else base/'build/pm/standard/plasma-nm-6.8.4.tar.xz'
    if hashlib.sha256(source.read_bytes()).hexdigest() != '74111ea898fa1fc5f72c895f22a261d1c8c2a4990ba6b4991be7458258570ced':
        raise ValueError('unexpected plasma-nm source')
    target = 'kcms/kcm_wifi_mobile/ui/main.qml'
    with tarfile.open(source) as tar:
        original = tar.extractfile('plasma-nm-6.8.4/'+target).read()
    src = path/target
    src.parent.mkdir(parents=True)
    src.write_bytes(original)
    patch = base/'packages/plasma-nm/interactive-wifi.patch'
    subprocess.run(['patch', '-Np1', '--fuzz=0', '-i', patch], cwd=path, check=True)
    for variant, page in [('mobile',original.decode()), ('fixed',src.read_text())]:
        (path/(variant+'.qml')).write_text(page)
        subprocess.run(['/usr/lib/qt6/libexec/qmlcachegen','-o',variant+'.qmlc',variant+'.qml'],cwd=path,check=True)
        body=page[page.index('checked: enabledConnections.wirelessEnabled'):].split('            }\n\n            FormCard.FormDelegateSeparator')[0]
        qml='''import QtQuick
import QtQuick.Controls
import QtTest
TestCase {
        name: "VARIANT"
        when: windowShown
        visible: true
        width: 260
        height: 200
        QtObject { id: enabledConnections; property bool wirelessEnabled: false }
        QtObject {
            id: handler
            property var requests: []
            function enableWireless(b) { requests.push(b) }
        }
        SwitchDelegate {
            id: wifiSwitch
            width: 250
            height: 80
            visible: true
            BODY
        }
        function test_press() {
            enabledConnections.wirelessEnabled=true
            handler.requests=[]
            mouseClick(wifiSwitch, 50, 40)
            var count=0
            while(handler.requests.length && count < 10) {
                enabledConnections.wirelessEnabled=handler.requests.shift()
                count++
            }
            console.log("VARIANT", "writes",count,"pending",handler.requests.length)
            if ("VARIANT"==="fixed") {
                compare(count,1)
                compare(enabledConnections.wirelessEnabled,false)
                enabledConnections.wirelessEnabled=true
                compare(wifiSwitch.checked,true)
                compare(handler.requests.length,0)
            } else {
                verify(count > 1)
            }
        }
}
'''
        (path/Path('tst_'+variant+'.qml')).write_text(qml.replace('BODY',body).replace('VARIANT',variant))
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software')
    subprocess.run(['/usr/lib/qt6/bin/qmltestrunner', '-input', '.'],env=env,cwd=path,check=True)

with TemporaryDirectory() as tmp:
    run(Path(__file__).resolve().parents[2], Path(tmp))
