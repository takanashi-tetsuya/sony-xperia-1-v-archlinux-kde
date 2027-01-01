# SPDX-License-Identifier: MIT
"""Bridge the UCM voice sink's software volume to the hostless voice DSP."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from gi.repository import GLib

UNITY = 65536
DEFAULTS = {'receiver': 2, 'speaker': 4}


def preferences():
    directory = os.environ.get('XDG_STATE_HOME') or Path.home()/'.local/state'
    return Path(directory)/'xperia-voice'/'levels.json'


def load(path):
    try:
        data = json.loads(path.read_text())
        if (isinstance(data, dict) and data.keys() == DEFAULTS.keys()
                and all(type(v) is int and 0 <= v <= 7 for v in data.values())):
            return data
    except (OSError, ValueError):
        pass
    return DEFAULTS.copy()


def save(path, levels):
    temp = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as out:
            temp = Path(out.name)
            json.dump(levels, out)
        temp.replace(path)
    except OSError:
        print('XperiaVoice level save failed', flush=True)
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass


def sink(rows):
    """A speakerphone call still uses the same stereo Earpiece policy PCM."""
    matches = []
    for row in rows:
        port = row.get('active_port')
        if isinstance(port, dict):
            port = port.get('name')
        if not re.fullmatch(r'alsa_output\.platform-sound[\w.-]*', row.get('name', '')):
            continue
        if port != '[Out] Earpiece':
            continue
        values = [channel['value'] for channel in row['volume'].values()]
        if len(values) != 2 or any(type(v) is not int or v < 0 for v in values):
            continue
        if type(row['index']) is not int or type(row['mute']) is not bool:
            continue
        matches.append((row['index'], min(UNITY, max(values)), row['mute']))
    return matches[0] if len(matches) == 1 else None


def step(value):
    # Eight positive bands. Zero means silence, not DSP level zero (audible).
    return min(7, (value - 1) * 8 // UNITY) if value > 0 else None


def pactl(*args):
    return subprocess.check_output(['pactl', *args], timeout=1, stderr=subprocess.DEVNULL)


class Bridge:
    """Only watch Pulse events while a real hostless route is active."""

    def __init__(self, agent):
        self.agent = agent
        self.process = None
        self.watch = self.pending = 0
        self.index = None
        self.fragment = b''

    def start(self):
        if not self.process:
            try:
                self.process = subprocess.Popen(
                    ['pactl', 'subscribe'], env=dict(os.environ, LC_ALL='C'),
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                fd = self.process.stdout.fileno()
                os.set_blocking(fd, False)
                self.watch = GLib.io_add_watch(fd, GLib.PRIORITY_DEFAULT,
                    GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.event)
            except OSError:
                self.stop()
                return
        self.sync()

    def stop(self):
        for source in (self.watch, self.pending):
            if source:
                GLib.source_remove(source)
        self.watch = self.pending = 0
        self.fragment = b''
        self.index = None
        if self.process:
            child, self.process = self.process, None
            child.stdout.close()
            child.terminate()
            try:
                child.wait(timeout=.2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()

    def event(self, fd, flags):
        try:
            chunk = os.read(fd, 8192)
        except BlockingIOError:
            return True
        except OSError:
            chunk = b''
        if not chunk:
            self.watch = 0
            self.stop()
            return False
        *lines, self.fragment = (self.fragment + chunk).split(b'\n')
        if not self.pending and any(b' on sink #' in line for line in lines):
            self.pending = GLib.timeout_add(40, self.refresh)
        return True

    def sync(self):
        # Forget the old route before consuming queued events. Never import
        # a volume restored by WirePlumber from a previous call or profile.
        self.index = None
        self.refresh()

    def refresh(self):
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = 0
        a = self.agent
        if a.state != 'active' or not self.process:
            return False
        try:
            current = sink(json.loads(pactl('-f', 'json', 'list', 'sinks')))
            if not current:
                self.index = None
                return False
            index, value, muted = current
            if index != self.index:
                # Set only this transient node, never @DEFAULT_SINK@.
                pactl('set-sink-volume', str(index), str((2*a.volume + 1)*UNITY//16))
                pactl('set-sink-mute', str(index), str(int(a.silent)))
                self.index = index
                print('XperiaVoice sink linked', flush=True)
            else:
                level = step(value)
                silent = muted or level is None
                if silent != a.silent or (not silent and level != a.volume):
                    a.output_change(a.volume if silent else level, silent)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            self.index = None
            print('XperiaVoice sink unavailable', flush=True)
        return False
