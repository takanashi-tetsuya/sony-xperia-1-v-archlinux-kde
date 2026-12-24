"""Exercise real Qt stream handling over a synthetic local camera peer."""
from pathlib import Path
import sys
import os
import struct
import socket

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mobile'))
from camera import Stream

left,right=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
right.settimeout(.5)
cam=Stream('imx888',lambda:left)
def opened(model,release=False):
    assert right.recv(60)==bytes([1])+model.encode()
    if release: released()
    fd=os.memfd_create('preview')
    try:
        os.write(fd,bytes([22,77,88,255])*192)
        socket.send_fds(right,[struct.pack('<BIIBII',1,8,8,1,3,256)],[fd])
    finally:
        os.close(fd)
    assert cam.read()==(1,None)
def frame():
    right.send(struct.pack('<BIIIQ',2,0,8,8,1))
def released():
    assert right.recv(20)==struct.pack('<BI',6,0)
opened('imx888')
frame()
cam.switch('imx650')
assert cam.read() is None and cam.count==0
opened('imx650')
frame()
cam.switch('imx650-long')
cam.switch('imx563')
assert cam.read() is None
opened('imx650-long',release=True)
opened('imx563')
for _ in range(6):
    frame()
    k,v=cam.read()
    assert k==2 and v.pixelColor(0,0).red()==88
    released()
assert cam.ready and cam.count==6
cam.close()
assert right.recv(20)==bytes([2])
right.close()
print('OK stale frames, tele slot reuse, rapid selections and close')
