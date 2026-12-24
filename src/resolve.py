import json,tarfile,re,os
from pathlib import Path
def fields(s):
    d={}
    for f in s.strip().split('\n\n'):
        if not f.strip():continue
        a,*b=f.splitlines()
        d[a.strip('%')]=b
    return d
def name(dep):return re.split('[<>=]',dep)[0]
local={}
for f in Path('local').glob('*/desc'):
    p=fields(f.read_text())
    local[p['NAME'][0]]=p
available={}
for repo in ('core','extra','alarm'):
    with tarfile.open('db/'+repo+'.db','r|gz') as t:
        groups={}
        for f in t:
            if not f.isfile():continue
            p=groups.setdefault(f.name.split('/')[0],dict(repo=repo))
            p.update(fields(t.extractfile(f).read().decode()))
        for p in groups.values():
            available.setdefault(p['NAME'][0],p)
def provides(pkgs):
    d={}
    for n,p in pkgs.items():
        for val in p.get('PROVIDES',[]):d.setdefault(name(val),[]).append(n)
    return d
here=provides(local)
there=provides(available)
plan={}
bad=set()
choices={'jack':'pipewire-jack','ttf-font':'ttf-dejavu','qt6-multimedia-backend':'qt6-multimedia-ffmpeg','phonon-qt6-backend':'phonon-qt6-vlc','libgl':'libglvnd','polkit-agent':'polkit-kde-agent','cron':'cronie','pipewire-session-manager':'wireplumber','qt6-wayland':'qt6-wayland','xdg-desktop-portal-impl':'xdg-desktop-portal-kde','qt6-imageformats':'qt6-imageformats','org.freedesktop.secrets':'kwallet','kde-cli-tools':'kde-cli-tools'}
def resolve(n,via):
    if n in local or n in here or n in plan or n in provides(plan):return
    if n not in available:
        ps=there.get(n,[])
        if not ps:bad.add((n,via));return
        if len(ps)>1:print(n,ps[:8],via)
        n=choices.get(n,ps[0])
    if n in plan:return
    p=available[n]
    plan[n]=p
    for dep in p.get('DEPENDS',[]):resolve(name(dep),n)
for n in 'base archlinuxarm-keyring linux-firmware-whence sudo e2fsprogs dosfstools nano which kmod openssh networkmanager wpa_supplicant iw wireless-regdb bluez bluez-utils pipewire pipewire-audio pipewire-pulse wireplumber alsa-utils polkit upower xorg-xwayland vulkan-freedreno mesa vulkan-icd-loader nftables iptables android-tools tar zstd python python-gobject python-cairo python-dbus python-pillow gstreamer gst-plugins-good gst-plugins-base libcamera libcamera-ipa libcamera-tools htop iio-sensor-proxy upower polkit-kde-agent powerdevil plasma-nm plasma-pa xdg-desktop-portal-kde qt6-wayland breeze-icons qqc2-breeze-style dolphin ntfs-3g exfatprogs dnsmasq libqmi qrencode networkmanager-qt kio-extras curl socat pciutils usbutils git rsync xz unzip udisks2 wayland-utils python-gobject python-numpy libgpiod python-pyqt6 python-dasbus python-pyudev gtk4 python-evdev python-cairo libadwaita ffmpeg python-pydbus python-yaml python-pyxdg libjpeg-turbo libseccomp nss psmisc strace adobe-source-han-sans-tw-fonts noto-fonts-emoji angelfish kclock kcalc koko plasma-camera kcontacts plasma-mobile plasma-settings kscreen bluedevil qmlkonsole plasma-workspace kscreenlocker breeze plasma-keyboard kactivitymanagerd plasma-integration qt6-virtualkeyboard'.split():resolve(n,'requested')
resolve('kwalletmanager', 'KDE Wi-Fi credential setup')
print('unsatisfied',bad)
print(len(plan), sum(int(p['CSIZE'][0]) for p in plan.values())//2**20, sum(int(p['ISIZE'][0]) for p in plan.values())//2**20)
for n,p in plan.items():
    for x in p.get('CONFLICTS',[]):
        if name(x) in local or name(x) in plan:print('conflict',n,x)
print('unsigned',[n for n,p in plan.items() if not p.get('PGPSIG')])
print('sensitive',[(n,p['VERSION'][0]) for n,p in plan.items() if re.search('mesa|egl|power|systemd|modem|pulseaudio|pipewire|bluetooth|fprint|network|libinput|login|pam|sensor|polkit|xdg-desktop|wayland',n)])
Path('plan.json').write_text(json.dumps(plan))
Path('packages.tsv').write_text(''.join(f"{n}\t{p['VERSION'][0]}\t{p['FILENAME'][0]}\t{p['SHA256SUM'][0]}\n" for n,p in sorted(plan.items())))
