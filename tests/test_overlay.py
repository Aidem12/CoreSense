import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
from coresense import prefs
from coresense.overlay import MARK, Overlay, build, steam_prefix

STEAM_LEVEL_2 = ("control=mangohud\nmangoapp_steam\nfsr_steam_sharpness=3\nnis_steam_sharpness=10\n"
                 "legacy_layout=0\nhorizontal\nbattery\ngpu_stats\ncpu_stats\nfps\n")


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class OverlayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.proc = self.root / "proc"
        self.config = self.root / "mangohud.abc"
        self.config.write_text(STEAM_LEVEL_2)
        self.process(40, "steam", b"MANGOHUD_CONFIGFILE=/elsewhere")
        self.process(77, "mangoapp", b"HOME=/home/deck\0MANGOHUD_CONFIGFILE=" + str(self.config).encode() + b"\0")
        self.clock = Clock()
        self.overlay = Overlay(self.root / "settings/steam.conf", self.proc, self.clock)
        self.prefs = prefs.validate({"overlay": {"enabled": True}})["overlay"]

    def process(self, pid, comm, environ):
        folder = self.proc / str(pid)
        folder.mkdir(parents=True)
        (folder / "comm").write_text(comm + "\n")
        (folder / "environ").write_bytes(environ)

    def test_finds_the_mangoapp_config_only(self):
        self.assertEqual(self.overlay.locate(), self.config)

    def test_build_keeps_steam_lines_and_dependencies(self):
        items = {key: False for key in prefs.ITEMS}
        items.update(cpu_temp=True, battery_time=True, tdp=True)
        text = build({**self.prefs, "items": items}, steam_prefix(STEAM_LEVEL_2), 15)
        lines = text.splitlines()
        self.assertEqual(lines[0], MARK)
        self.assertIn("fsr_steam_sharpness=3", lines)
        self.assertIn("horizontal", lines)
        # cpu_temp is drawn inside the CPU row, battery_time inside battery.
        for key in ("cpu_stats", "cpu_temp", "battery", "battery_time", "custom_text=TDP 15 W"):
            self.assertIn(key, lines)
        for key in ("fps=0", "gpu_stats=0", "frame_timing=0", "vram=0"):
            self.assertIn(key, lines)
        self.assertLess(lines.index("cpu_stats"), lines.index("battery"))

    def test_apply_in_place_and_restore_steam(self):
        inode = self.config.stat().st_ino
        self.assertTrue(self.overlay.sync(self.prefs, 15))
        text = self.config.read_text()
        self.assertTrue(text.startswith(MARK))
        self.assertEqual(self.config.stat().st_ino, inode)
        # Steam rewrites the file when the user changes level: it is reapplied
        # and the new Steam level becomes the one restored later.
        self.config.write_text(STEAM_LEVEL_2.replace("fps\n", "fps\nram\n"))
        self.overlay.sync(self.prefs, 15)
        self.assertTrue(self.config.read_text().startswith(MARK))
        self.overlay.sync({**self.prefs, "enabled": False}, 15)
        self.assertEqual(self.config.read_text(), STEAM_LEVEL_2.replace("fps\n", "fps\nram\n"))
        self.assertEqual(self.config.stat().st_ino, inode)

    def test_backup_survives_a_plugin_restart(self):
        self.overlay.sync(self.prefs, None)
        again = Overlay(self.root / "settings/steam.conf", self.proc, self.clock)
        again.locate()
        again.restore()
        self.assertEqual(self.config.read_text(), STEAM_LEVEL_2)

    def test_searches_processes_only_when_needed(self):
        scans = []
        real, overlay = self.proc, self.overlay

        class Proc:
            def iterdir(self):
                scans.append(1)
                return real.iterdir()

        overlay.proc = Proc()
        off = {**self.prefs, "enabled": False}
        (real / "77/comm").write_text("bash\n")
        for _ in range(30):                       # mangoapp missing: every 10 s, not every second
            overlay.sync(self.prefs, 15)
            self.clock.now += 1
        self.assertEqual(len(scans), 3)
        (real / "77/comm").write_text("mangoapp\n")
        self.clock.now += 10
        self.assertTrue(overlay.sync(self.prefs, 15))
        overlay.sync(off, 15)
        self.assertEqual(self.config.read_text(), STEAM_LEVEL_2)
        scans.clear()
        for _ in range(60):                       # off and restored: nothing to look for
            overlay.sync(off, 15)
            self.clock.now += 1
        self.assertEqual(scans, [])
        self.assertTrue(overlay.sync(self.prefs, 15))   # on again: applied at once
        self.assertTrue(self.config.read_text().startswith(MARK))

    def test_without_mangoapp_nothing_is_written(self):
        (self.proc / "77/comm").write_text("bash\n")
        self.assertFalse(self.overlay.sync(self.prefs, 15))
        self.assertEqual(self.config.read_text(), STEAM_LEVEL_2)


class PrefsTests(unittest.TestCase):
    def test_defaults_and_validation(self):
        data = prefs.validate({})
        self.assertFalse(data["auto_start"])
        self.assertFalse(data["overlay"]["enabled"])
        self.assertTrue(data["overlay"]["items"]["fps"])
        for bad in ({"auto_start": 1}, {"record": 1}, {"overlay": {"position": "middle"}},
                    {"overlay": {"font_size": 99}}, {"overlay": {"items": {"nope": True}}},
                    {"overlay": {"items": {"fps": "yes"}}}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                prefs.validate(bad)

    def test_load_falls_back_on_damage(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "preferences.json"
            path.write_text("{broken")
            self.assertEqual(prefs.load(path), prefs.DEFAULTS)
            prefs.save(path, {"auto_start": True})
            self.assertTrue(prefs.load(path)["auto_start"])


class FpsLowsTests(unittest.TestCase):
    def test_low_fps_share_one_row(self):
        from coresense.prefs import DEFAULTS as PREFS
        overlay = copy.deepcopy(PREFS["overlay"])
        overlay["items"].update(fps_low_1=True, fps_low_01=True)
        lines = build(overlay, [], 15).splitlines()
        self.assertIn("fps_metrics=0.01,0.001", lines)
        self.assertLess(lines.index("fps"), lines.index("fps_metrics=0.01,0.001"))
        overlay["items"].update(fps_low_1=False)
        self.assertIn("fps_metrics=0.001", build(overlay, [], 15).splitlines())
        overlay["items"].update(fps_low_01=False)
        self.assertNotIn("fps_metrics", build(overlay, [], 15))
