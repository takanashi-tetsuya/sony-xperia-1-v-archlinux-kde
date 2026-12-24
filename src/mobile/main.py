#!/usr/bin/python3
from pathlib import Path
import sys
from PyQt6.QtCore import QUrl,Qt,QTimer
from PyQt6.QtWidgets import QApplication
from PyQt6.QtQml import QQmlApplicationEngine,qmlRegisterType
from dbus.mainloop.glib import DBusGMainLoop
import dbus, dbus.service

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))


def tel_number(uri):
    from phone import number
    from urllib.parse import unquote
    return number(unquote(uri[4:])) if uri[:4].lower()=='tel:' else ''

def start(mode,peer=''):
    camera=mode in ('camera','shutter')
    name='Camera' if camera else ('Messages' if mode=='sms' else 'Phone')
    service='org.xperia.'+name
    app=QApplication([service])
    app.setDesktopFileName(service)
    app.setApplicationName(service)
    DBusGMainLoop(set_as_default=True)
    session=dbus.SessionBus()
    try:
        owner=dbus.service.BusName(service,session,do_not_queue=True)
    except dbus.exceptions.NameExistsException:
        existing=dbus.Interface(session.get_object(service,'/Window',introspect=False),'org.xperia.Window')
        if peer:existing.Prefill(peer,timeout=3)
        existing.Show(mode=='shutter',timeout=3)
        return 0

    engine=QQmlApplicationEngine()
    if camera:
        from camera import Camera,Preview
        qmlRegisterType(Preview,'Xperia',1,0,'Preview')
        backend=Camera()
    else:
        from phone import Phone
        backend=Phone()
    ctx=engine.rootContext()
    ctx.setContextProperty('backend',backend)
    ctx.setContextProperty('messagesMode',mode=='sms')
    engine.load(QUrl.fromLocalFile(str(HERE/('Camera.qml' if camera else 'Phone.qml'))))
    if not engine.rootObjects():return 2
    win=engine.rootObjects()[0]
    if camera:
        backend.view=win.findChild(Preview,'preview')
        app.aboutToQuit.connect(backend.stop)
    elif mode=='sms':backend.select('')

    class Window(dbus.service.Object):
        @dbus.service.method('org.xperia.Window',in_signature='s',out_signature='')
        def Prefill(self,peer):
            if mode=='dial':win.tel(str(peer))

        @dbus.service.method('org.xperia.Window',in_signature='b',out_signature='')
        def Show(self,shutter):
            if camera and shutter and win.isActive():
                backend.photo()
            else:
                win.show()
                win.raise_()
                win.requestActivate()

    endpoint=Window(session,'/Window')
    if peer:win.tel(peer)
    def update():backend.active(win.isActive() and win.isVisible())
    win.activeChanged.connect(update)
    win.visibleChanged.connect(update)
    QTimer.singleShot(0,update)
    return app.exec()

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='dial':
        peer=tel_number(sys.argv[2])
        sys.exit(start('dial',peer) if peer else 64)
    if len(sys.argv)!=2 or sys.argv[1] not in ('camera','shutter','dial','sms'):sys.exit(64)
    sys.exit(start(sys.argv[1]))
