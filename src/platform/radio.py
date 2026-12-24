"""One-shot PDX234 radio identity fallback. Never print a serial or an address."""
import ctypes
import fcntl
import hashlib
from pathlib import Path
import re
import socket
import struct
import sys
import time


def serial():
    try:
        value = Path('/sys/devices/soc0/serial_number').read_bytes().splitlines()[0]
    except FileNotFoundError:
        match = re.search(rb'(?:^| )androidboot\.serialno=([^\s]+)', Path('/proc/cmdline').read_bytes())
        value = match[1] if match else b''
    if not 0 < len(value) < 128:
        raise ValueError('no stable device identity')
    return value


def identity(kind, value):
    # Preserve identifiers from older roots, including Bluetooth pairing keys.
    data = b'radio-addr ' + kind.encode('ascii') + b'\0' + value
    addr = bytearray(hashlib.sha256(data).digest()[:6])
    if kind == 'wifi':
        addr[0] = (addr[0] & 0xfc) | 2
    elif kind == 'bluetooth':
        if 0x9e8b00 <= int.from_bytes(addr[3:], 'big') <= 0x9e8b3f:
            addr[3] ^= 1
    else:
        raise ValueError('unknown radio')
    return bytes(addr)


def needs_wifi(node):
    return (node.is_dir() and b'pci17cb,1107' in (node / 'compatible').read_bytes().split(b'\0')
            and not any((node / key).exists() for key in ('local-mac-address', 'mac-address')))


def wifi(name):
    if not re.fullmatch(r'wl[a-zA-Z0-9_.-]{1,13}', name):
        return
    dev = Path('/sys/class/net') / name
    if not (dev / 'phy80211').exists() or not needs_wifi(dev / 'device/of_node'):
        return
    addr = identity('wifi', serial())
    if (dev / 'address').read_text().strip() != addr.hex(':'):
        # SIOCSIFHWADDR, struct ifreq on arm64. Never bring a running link down.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            request = struct.pack('=16sH6s16x', name.encode(), 1, addr)
            fcntl.ioctl(sock, 0x8924, request)
    print('Xperia radio wifi fallback')


# Linux include/net/bluetooth/mgmt.h. A bounded request on a control socket
# avoids parsing localized CLI output or passing an address on the command line.
ALL = 0xffff
LIST, UNCONFIGURED, CONFIG, SET_ADDRESS = 0x0003, 0x0036, 0x0037, 0x0039


def request(sock, opcode, index=ALL, data=b''):
    sock.sendall(struct.pack('<HHH', opcode, index, len(data)) + data)
    while True:
        packet = sock.recv(65541)
        event, device, size = struct.unpack_from('<HHH', packet)
        if device != index or event not in (1, 2):
            continue
        if len(packet) != size + 6 or size < 3:
            raise ValueError('invalid MGMT reply')
        command, status = struct.unpack_from('<HB', packet, 6)
        if command == opcode:
            if status or event != 1:
                raise RuntimeError(f'MGMT operation {opcode} failed ({status})')
            return packet[9:]


def indices(data):
    count, = struct.unpack_from('<H', data)
    return struct.unpack(f'<{count}H', data[2:])


def provision(query, index):
    for _ in range(60):
        if index in indices(query(LIST)):
            return 'configured'
        if index in indices(query(UNCONFIGURED)):
            _, supported, missing = struct.unpack('<HII', query(CONFIG, index))
            if not (supported & missing & 2):
                return 'no-address-request'
            query(SET_ADDRESS, index, identity('bluetooth', serial())[::-1])
            return 'fallback'
        time.sleep(0.2)
    raise TimeoutError('HCI setup not complete')


def bluetooth(name):
    if not re.fullmatch(r'hci[0-9]{1,4}', name):
        raise ValueError('unexpected HCI device')
    dev = (Path('/sys/class/bluetooth') / name).resolve(strict=True)
    if not any(b'qcom,wcn7850-bt' in node.read_bytes().split(b'\0')
               for node in (p / 'of_node/compatible' for p in dev.parents) if node.is_file()):
        return
    with socket.socket(socket.AF_BLUETOOTH, socket.SOCK_RAW, socket.BTPROTO_HCI) as sock:
        # Bind HCI_CHANNEL_CONTROL. Older Python versions only expose RAW.
        address = struct.pack('=HHH', socket.AF_BLUETOOTH, ALL, 3)
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.bind(sock.fileno(), address, len(address)) != 0:
            raise OSError(ctypes.get_errno(), 'cannot bind MGMT socket')
        sock.settimeout(2)
        result = provision(lambda *args: request(sock, *args), int(name[3:]))
        print('Xperia radio bluetooth', result)


if __name__ == '__main__':
    {'wifi': wifi, 'bluetooth': bluetooth}[sys.argv[1]](sys.argv[2])
