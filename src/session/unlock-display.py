"""Restore DPMS on a local logind lock -> unlock transition, as the user."""
import os
import subprocess
import re
from pathlib import Path

LOGIN = "org.freedesktop.login1"
SESSION = LOGIN + ".Session"
PROPERTIES = "org.freedesktop.DBus.Properties"


def local_unlocked(props, uid):
    return (props.get("User", (None,))[0] == uid
            and props.get("Seat", (None,))[0] == "seat0"
            and props.get("Type") == "wayland"
            and props.get("Class") == "user"
            and props.get("Active") and not props.get("LockedHint", True))


def wayland_socket(runtime, preferred):
    sockets = [path.name for path in runtime.glob("wayland-*")
               if re.fullmatch(r"wayland-[0-9]+", path.name)
               and not path.is_symlink() and path.is_socket()
               and path.stat().st_uid == os.getuid()]
    if preferred in sockets:
        return preferred
    return sockets[0] if len(sockets) == 1 else None


def turn_on():
    runtime = Path("/run/user") / str(os.getuid())
    try:
        display = wayland_socket(runtime, os.getenv("WAYLAND_DISPLAY"))
        if not display:
            print("display-error 20")
            return
        env = dict(XDG_RUNTIME_DIR=str(runtime), WAYLAND_DISPLAY=display)
        helper = Path(__file__).resolve().with_name("xperia-panel-on")
        result = subprocess.run([helper], env=env, timeout=4,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode == 0:
            print("display-on")
        else:
            print("display-error", result.returncode)
    except subprocess.TimeoutExpired:
        print("display-error 21")
    except OSError:
        print("display-error 22")


class Monitor:
    def __init__(self, read, wake):
        self.read = read
        self.wake = wake
        self.locked = None

    def changed(self, interface, fields, invalidated, path=None):
        if interface != SESSION or "LockedHint" not in fields:
            return
        if fields["LockedHint"]:
            self.locked = path
        elif self.locked == path and path:
            self.locked = None
            if local_unlocked(self.read(path), os.getuid()):
                self.wake()


def main():
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib

    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()

    def read(path):
        obj = bus.get_object(LOGIN, path, introspect=False)
        try:
            return dbus.Interface(obj, PROPERTIES).GetAll(SESSION, timeout=2)
        except dbus.DBusException:
            return {}

    monitor = Monitor(read, turn_on)
    bus.add_signal_receiver(monitor.changed, signal_name="PropertiesChanged",
                            dbus_interface=PROPERTIES, bus_name=LOGIN,
                            arg0=SESSION, path_keyword="path")
    print("display-ready")
    GLib.MainLoop().run()


if __name__ == "__main__":
    main()
