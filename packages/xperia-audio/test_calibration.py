import contextlib
import io
import runpy
import struct
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

m = runpy.run_path(str(Path(__file__).with_name("speaker-cal.py")))


class TestCalibration(unittest.TestCase):
    def test_restored_path(self):
        reset = m["disconnect_restored_route"]
        speaker = m["SPK"]
        with tempfile.TemporaryDirectory() as folder:
            card = Path(folder)
            (card / "id").write_text("XperiaPDX234")
            playback = card / "pcm0p/sub0/status"
            capture = card / "pcm1c/sub0/status"
            for f in [playback, capture]:
                f.parent.mkdir(parents=True)
                f.write_text("closed")
            state = {speaker:"on,off", "Headphone Jack":"off", "Voice Call Switch":"off"}
            writes = []
            with patch.dict(reset.__globals__, ctl=state.get,
                            setmix=lambda key,value: writes.append((key,value))):
                for name, value in [(speaker, "on,on"), ("Voice Call Switch", "on"),
                                    ("Headphone Jack", "on")]:
                    with patch.dict(state, {name:value}), self.assertRaises(RuntimeError):
                        reset(card)
                for status in [playback, capture]:
                    status.write_text("RUNNING")
                    with self.assertRaises(RuntimeError):
                        reset(card)
                    status.write_text("closed")
                with patch.dict(state, {speaker:"off,off"}):
                    reset(card)
                self.assertEqual(writes, [])
                reset(card)
                self.assertEqual(writes, [
                    ("L Digital PCM Volume", 0), ("R Digital PCM Volume", 0),
                    ("L AMP Enable Switch", "off"), ("R AMP Enable Switch", "off"),
                    (speaker, "off"),
                ])

    def exercise_resume(self, states, error=None):
        awake = m["awake"]
        elapsed = 0.0
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            amps = [root / bus / "power" for bus in ("11-0030", "11-0031")]
            for power, initial in zip(amps, ["auto", "on"]):
                power.mkdir(parents=True)
                (power / "control").write_text(initial)

            def controls():
                return [(p / "control").read_text() for p in amps]

            def advance(delay):
                nonlocal elapsed
                self.assertEqual(controls(), ["on", "on"])
                elapsed += delay
                for power, state in zip(amps, states[0]):
                    (power / "runtime_status").write_text(state)
                if len(states) > 1:
                    states.pop(0)

            for power, state in zip(amps, states.pop(0)):
                (power / "runtime_status").write_text(state)
            with patch.dict(awake.__wrapped__.__globals__, Path=lambda _: root), \
                    patch("time.monotonic", lambda: elapsed), patch("time.sleep", advance):
                if error:
                    with self.assertRaisesRegex(RuntimeError, error):
                        with awake():
                            self.fail("calibration entered before resume")
                else:
                    with awake():
                        self.assertEqual(controls(), ["on", "on"])
            self.assertEqual(controls(), ["auto", "on"])
            return elapsed

    def test_resume_pair(self):
        self.assertEqual(self.exercise_resume([("active", "active")]), 0)
        delay = self.exercise_resume([("resuming", "active"), ("active", "suspended"),
                                      ("active", "active")])
        self.assertAlmostEqual(delay, 0.05)

    def test_resume_timeout(self):
        stuck = [("suspended", "active")] * 2
        self.assertAlmostEqual(self.exercise_resume(stuck, "resume timeout"), 2.0)

    def test_resume_error(self):
        for status in ("error", "unsupported", ""):
            self.assertEqual(self.exercise_resume([("active", status)], "PM error"), 0)

    def read(self, values):
        data = bytearray(m["BLOCK"])
        struct.pack_into("<I", data, 0, m["MAGIC"])
        forbidden = set()
        for i, (unit, val) in enumerate([(777, 7)] + values):
            pos = 12 + 20 * i
            struct.pack_into("<IIIII", data, pos, unit, 4, m["MAGIC"], 0, val)
            if unit not in m["UNIT"]:
                forbidden.update(range(pos + 16, pos + 20))

        def read(size, offset):
            self.assertTrue(forbidden.isdisjoint(range(offset, offset + size)))
            return bytes(data[offset : offset + size]).ljust(size, b"\0")

        with contextlib.redirect_stdout(io.StringIO()):
            return m["validate"](m["scan"](read))

    def test_ufs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            part = m["audio_partition"]

            def add(name, label, ctrl="1d84000.ufshc"):
                dev = root / ctrl / name
                dev.mkdir(parents=True)
                (dev / "uevent").write_text("PARTNAME=" + label + "\n")
                (dev / "size").write_text("16384")
                (root / name).symlink_to(dev)

            add("sda1", "other")
            add("sdb1", "TA", "usb")
            self.assertRaises(RuntimeError, part, root)
            add("sdc1", "TA")
            self.assertEqual(part(root).name, "sdc1")
            (root / "sdc1" / "size").write_text("500")
            self.assertRaises(RuntimeError, part, root)
            add("sdd1", "TA")
            self.assertRaises(RuntimeError, part, root)

    def test_units(self):
        values = list(zip(m["UNIT"], [1200, 1, 1201, 1222, 1, 1223]))
        self.assertEqual(self.read(values)["R"][0], 1222)
        self.assertEqual(self.read(values + values)["L"][0], 1200)
        for bad in [values[:-1], values + [(4703, 3)], values[:-1] + [(4711, 1222)]]:
            self.assertRaises(RuntimeError, self.read, bad)

    def test_protection(self):
        func = m["check_active"]
        g = func.__globals__
        orig = g["dsp"], g["ctl"]
        cal = {"L": [1200, 1, 1201], "R": [1222, 1, 1223]}
        states = {
            "CSPL_ENABLE": 1,
            "CSPL_ERRORNO": 0,
            "CAL_SET_STATUS": 2,
            "HALO_STATE": 9,
        }
        try:
            g["ctl"] = lambda k: (
                "off" if k == "Headphone Jack" else ("3" if "DACPCM" in k else "on")
            )
            g["dsp"] = lambda s, k: states.get(k, cal[s][0])
            func(cal)
            for key in list(states):
                states[key] += 1
                self.assertRaises(RuntimeError, func, cal)
                states[key] -= 1
            states["CAL_R_SELECTED"] = cal["L"][0]
            self.assertRaises(RuntimeError, func, cal)
        finally:
            g["dsp"], g["ctl"] = orig

    def test_limit(self):
        limit = runpy.run_path(str(Path(__file__).with_name("speaker-limit")))[
            "corrections"
        ]
        name = "alsa_output.platform-sound.HiFi__Speaker__sink"
        dev = {
            "name": name,
            "active_port": "[Out] Speaker",
            "volume": {"front-left": {"value": 72092}, "front-right": {"value": 36046}},
        }
        self.assertEqual(list(limit([dev])), [[name, "65536", "32768"]])
        self.assertFalse(
            list(
                limit(
                    [
                        dict(dev, active_port="[Out] Headphones"),
                        dict(dev, name="bluez_output.other"),
                    ]
                )
            )
        )
        dev["volume"]["front-left"]["value"] = 65536
        self.assertFalse(list(limit([dev])))


if __name__ == "__main__":
    unittest.main()
