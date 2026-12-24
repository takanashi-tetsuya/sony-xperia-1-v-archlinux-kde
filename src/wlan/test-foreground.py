"""Exercise the packaged scan timer with two real offscreen windows."""
import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory

base = Path(__file__).resolve().parents[2]
archive = base/'build/pm/standard/plasma-nm-6.8.4.tar.xz'
assert hashlib.sha256(archive.read_bytes()).hexdigest() == '74111ea898fa1fc5f72c895f22a261d1c8c2a4990ba6b4991be7458258570ced'
target = 'kcms/kcm_wifi_mobile/ui/main.qml'
with TemporaryDirectory() as tmp:
    work = Path(tmp)
    src = work/target
    src.parent.mkdir(parents=True)
    with tarfile.open(archive) as tar:
        src.write_bytes(tar.extractfile('plasma-nm-6.8.4/'+target).read())
    for variant in ('stock', 'patched', 'packaged'):
        if variant != 'stock':
            patch = 'foreground-scan.patch' if variant == 'patched' else 'interactive-wifi.patch'
            subprocess.run(['patch','-Np1','--fuzz=0','-i',base/'packages/plasma-nm'/patch],cwd=work,check=True)
        subprocess.run(['/usr/lib/qt6/libexec/qmlcachegen','-o',work/'page.qmlc',src],check=True)
        page = src.read_text()
        start = page.index('    Component.onCompleted:' if variant=='stock' else '    Timer {')
        timer = page[start:page.index('    ConnectDialog {', start)].replace('interval: 10200', 'interval: 80')
        assert 'interval: 80' in timer
        test = """import QtQuick
import QtTest
TestCase {
    name: "VARIANT"
    when: windowShown
    Window {
        id: primary
        transientParent: null
        width: 200
        height: 300
        Item {
            id: root
            QtObject {
                id: handler
                property int requests: 0
                function requestScan() { requests++ }
            }
            TIMER
        }
    }
    Window { id: other; transientParent: null; width: 220; height: 300 }
    function test_lifecycle() {
        if ("VARIANT" !== "stock") {
            wait(120)
            compare(handler.requests, 0)
        }
        primary.show()
        primary.requestActivate()
        tryCompare(primary, "active", true)
        tryVerify(() => handler.requests >= 2)
        other.show()
        other.requestActivate()
        tryCompare(primary, "active", false)
        verify(root.visible)
        let before = handler.requests
        wait(240)
        if ("VARIANT" === "stock") {
            verify(handler.requests > before)
        } else {
            compare(handler.requests, before)
            primary.requestActivate()
            tryCompare(primary, "active", true)
            tryVerify(() => handler.requests > before)
            root.visible = false
            before = handler.requests
            wait(200)
            compare(handler.requests, before)
            root.visible = true
            tryVerify(() => handler.requests > before)
        }
        other.close()
        primary.close()
    }
}
"""
        (work/'tst_scan.qml').write_text(test.replace('TIMER',timer).replace('VARIANT',variant))
        env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software')
        subprocess.run(['/usr/lib/qt6/bin/qmltestrunner','-input','tst_scan.qml'],cwd=work,env=env,check=True)
