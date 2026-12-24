"""Private libcamera client for a Qt Quick scene. No direct V4L2 or privileged access."""
from datetime import datetime
import os
from pathlib import Path
import tempfile
import time

from native import CameraStream,connect
from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot, QTimer, QRectF, QStandardPaths
from PyQt6.QtGui import QImage, QDesktopServices
from PyQt6.QtCore import QUrl
from PyQt6.QtQuick import QQuickPaintedItem

LENSES = ['imx563','imx888','imx650','imx650-long','imx663']


class Preview(QQuickPaintedItem):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.image=QImage()

    def rect(self):
        if self.image.isNull(): return QRectF()
        s=min(self.width()/self.image.width(),self.height()/self.image.height())
        w,h=s*self.image.width(),s*self.image.height()
        return QRectF((self.width()-w)/2,(self.height()-h)/2,w,h)

    def paint(self, painter):
        if not self.image.isNull():
            painter.drawImage(self.rect(), self.image)


class Stream(CameraStream):
    def read(self):
        item=super().read()
        if item is not None and item[0]==2:
            w,h,pixels=item[1]
            return 2,QImage(pixels,w,h,w*4,QImage.Format.Format_RGB32).copy()
        return item


def save_photo(photo):
    directory=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation))/'Camera'
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    # Publish only after the backend reports Saved and the JPEG has decoded.
    with tempfile.NamedTemporaryFile(dir=directory,delete=False,prefix='.capture-') as tmp:
        path=Path(tmp.name)
        try:
            tmp.write(photo)
            tmp.flush()
            os.fsync(tmp.fileno())
            target=directory/datetime.now().strftime("Xperia_%Y%m%d_%H%M%S_%f.jpg")
            os.link(path,target)
            return target
        finally: path.unlink(missing_ok=True)


class Camera(QObject):
    state=pyqtSignal(str,bool,bool)
    saved=pyqtSignal()
    def __init__(self):
        super().__init__()
        self.stream=self.pending=self.last=None
        self.index=1
        self.seq=0
        self.live=False
        self.view=None
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.pump)

    def stop(self):
        self.timer.stop()
        if self.stream: self.stream.close()
        if self.pending: self.pending.close()
        self.stream=self.pending=None
        if self.view is not None:
            self.view.image=QImage()
            self.view.update()

    @pyqtSlot(bool)
    def active(self,on):
        self.live=on
        if on and not self.stream: self.lens(self.index)
        if not on and not self.pending: self.stop()

    @pyqtSlot(int)
    def lens(self,index):
        if self.pending or not 0<=index<len(LENSES): return
        if self.live and self.stream:
            if self.index==index:return
            self.index=index
            self.state.emit('正在切換鏡頭…',False,False)
            self.view.image=QImage()
            self.view.update()
            try:self.stream.switch(LENSES[index])
            except OSError:self.fail()
            return
        self.stop()
        self.index=index
        self.state.emit('正在開啟鏡頭…',False,False)
        if not self.live:return
        try:
            self.stream=Stream(LENSES[index])
            self.timer.start(15)
        except Exception: self.fail()

    def fail(self):
        self.stop()
        self.state.emit('相機無法使用，請點選鏡頭重試',False,False)

    @pyqtSlot(float,float,result=bool)
    def focus(self,x,y):
        r=self.view.rect()
        if r.isEmpty() or not self.stream:return False
        try:return self.stream.focus((x-r.x())/r.width(),(y-r.y())/r.height())
        except OSError:
            self.fail()
            return False

    @pyqtSlot()
    def photo(self):
        if not self.live or not self.stream or not self.stream.ready or self.pending:return
        try:
            self.seq+=1
            self.pending=os.fdopen(os.memfd_create('xperia-jpeg',os.MFD_CLOEXEC),'w+b')
            self.timeout=time.monotonic()+20
            self.stream.shoot(self.seq,self.pending.fileno())
            self.state.emit('拍攝中…',False,True)
        except OSError:self.fail()

    def finish(self,ok):
        result='拍攝失敗'
        try:
            if ok:
                self.pending.seek(0)
                buf=self.pending.read((48<<20)+1)
                if len(buf)>48<<20 or QImage.fromData(buf,'JPEG').isNull():
                    raise ValueError('JPEG')
                self.last=save_photo(buf)
                self.saved.emit()
                result='已儲存至 Pictures/Camera'
        except (OSError,ValueError):result='未能儲存照片'
        self.pending.close()
        self.pending=None
        self.state.emit(result,True,False)
        if not self.live:self.stop()

    @pyqtSlot()
    def review(self):
        if self.last and self.last.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last)))

    def pump(self):
        try:
            if self.pending and time.monotonic()>self.timeout:raise TimeoutError
            for _ in range(4):
                if not self.stream:return
                reply=self.stream.read()
                if reply is None:return
                kind,value=reply
                if kind==2:
                    self.view.image=value
                    self.view.update()
                    if self.stream.count==6:self.state.emit('',True,False)
                elif kind==5 and value==0:self.fail()
                elif self.pending and value==self.seq:
                    if kind==3:self.state.emit('正在合成…',False,True)
                    elif kind in (4,5):self.finish(kind==4)
        except Exception:self.fail()
