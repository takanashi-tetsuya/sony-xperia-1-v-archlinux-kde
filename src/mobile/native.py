"""Private camera transport for Xperia Camera and Xperia Video."""
from contextlib import suppress
import mmap
import select
import struct
import time
import os
from pathlib import Path
import socket
import subprocess
import threading


def connect():
    binary = Path('/usr/lib/modules') / os.uname().release / 'libexec/xperia-camera'
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        with child:
            proc = subprocess.Popen(
                [binary], stdin=child, stdout=subprocess.DEVNULL, close_fds=True,
                env=dict(os.environ, LIBCAMERA_LOG_LEVELS='*:ERROR'),
            )
        threading.Thread(target=proc.wait, daemon=True).start()
        return parent
    except BaseException:
        parent.close()
        raise


class CameraStream:
    def __init__(self, lens, factory=connect):
        self.pool=None
        self.ready=False
        self.count=0
        self.lens=lens
        self.target=lens
        self.same_pool=False
        self.sock=factory()
        try:
            self.sock.settimeout(.3)
            self.sock.sendall(b'\1'+lens.encode('ascii'))
            self.deadline=time.monotonic()+12
        except Exception:
            self.close()
            raise

    def switch(self, lens):
        # One helper per foreground application. Coalesce further taps until
        # the previous Opened reply identifies which buffer pool we own.
        self.target=lens
        if self.pool is None or self.lens==lens:
            return
        self.same_pool=self.lens.startswith('imx650') and lens.startswith('imx650')
        self.ready=False
        self.count=0
        self.pool.close()
        self.pool=None
        self.lens=lens
        self.deadline=time.monotonic()+12
        self.sock.sendall(bytes([1])+lens.encode('ascii'))

    def close(self):
        with suppress(OSError): self.sock.send(b'\2')
        self.sock.close()
        if self.pool is not None:
            self.pool.close()
            self.pool=None

    def read(self):
        if time.monotonic()>self.deadline: raise TimeoutError
        if not select.select([self.sock],[],[],0)[0]: return None
        data,fds,flags,_=socket.recv_fds(self.sock,4096,3)
        try:
            if not data or flags & (socket.MSG_TRUNC|socket.MSG_CTRUNC):
                raise OSError('Disconnected')
            kind=data[0]
            if kind==1 and len(fds)==1 and self.pool is None:
                _,_,_,self.focusable,self.slots,self.size=struct.unpack('<BIIBII',data)
                length=self.slots*self.size
                if not 1<=self.slots<=32 or not 4<=length<=min(256<<20,os.fstat(fds[0]).st_size):
                    raise ValueError('pool')
                self.pool=mmap.mmap(fds[0],length,access=mmap.ACCESS_READ)
                if self.target!=self.lens:
                    self.switch(self.target)
                return kind,None
            if fds: raise ValueError('unexpected file')
            if kind==2 and self.pool is None:
                # Old frames already in the socket precede the new Opened.
                # Only optical presets reuse the same shared memory.
                if self.same_pool:
                    _,slot,_,_,_=struct.unpack('<BIIIQ',data)
                    self.sock.sendall(struct.pack('<BI',6,slot))
                return None
            if kind==2 and self.pool is not None:
                _,slot,w,h,_=struct.unpack('<BIIIQ',data)
                if slot>=self.slots or not 0<w<=4096 or not 0<h<=4096 or w*h*4>self.size:
                    raise ValueError('slot')
                start=slot*self.size
                pixels=self.pool[start:start+w*h*4]
                self.sock.sendall(struct.pack('<BI',6,slot))
                self.deadline=time.monotonic()+6
                self.count+=1
                self.ready=self.count>=6
                return kind,(w,h,pixels)
            if kind in (3,4,5):
                return kind,struct.unpack_from('<I',data,1)[0]
            raise ValueError('packet')
        finally:
            for fd in fds: os.close(fd)

    def focus(self,x,y):
        if self.ready and self.focusable and 0<=x<=1 and 0<=y<=1:
            self.sock.sendall(struct.pack('<Bff',3,x,y))
            return True
        return False

    def shoot(self,n,fd):
        if not self.ready: raise OSError('pending')
        if socket.send_fds(self.sock,[struct.pack('<BI',5,n)],[fd])!=5:
            raise OSError('short packet')
