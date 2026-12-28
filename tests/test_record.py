"""Local record of each game and its summary."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
from coresense import record
from coresense.control import DEFAULTS
from coresense.record import Recorder, about, downloads

STATUS = {"floor": 3000, "command": 3100, "hold": 2900, "full": False}


class RecordTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.recorder = Recorder(self.dir / "log" / "partidas.csv")

    def play(self, start, seconds, app=570, temp=70, rpm=4000, on=True, note="", config=DEFAULTS):
        for i in range(seconds):
            t = temp(i) if callable(temp) else temp
            speed = rpm(i) if callable(rpm) else rpm
            if self.recorder.add(start + i, app, {"cpu": t, "gpu": t - 3, "rpm": speed}, 14.2, 15,
                                 config, STATUS if on else {}, on, note):
                self.recorder.flush()

    def test_summary_of_each_game_newest_first(self):
        self.play(1000, 200, temp=lambda i: 81 if i < 20 else 76 if i < 60 else 70)
        self.play(1200, 100, app=0)                       # menu: not a game
        self.play(1300, 120, app=620, on=False)
        self.play(1420, 30, app=99)                       # too short to say anything
        self.recorder.flush()
        portal, dota = self.recorder.sessions()
        self.assertEqual((portal["app"], portal["mode"], portal["minutes"]), (620, None, 2))
        self.assertEqual((dota["app"], dota["mode"], dota["peak"]), (570, "normal", 81))
        self.assertEqual((dota["over"], dota["ceiling"], dota["rpm"]), (30, 10, 4000))

    def test_a_pause_is_the_same_game_and_a_long_one_is_not(self):
        self.play(1000, 100)
        self.play(1000 + 400, 100)
        self.play(1500 + record.GAP + 60, 100)
        self.recorder.flush()
        self.assertEqual([game["minutes"] for game in self.recorder.sessions()], [2, 3])

    def test_counts_surges_not_slow_changes(self):
        self.play(1000, 300, rpm=lambda i: 3000 + i * 10)
        self.recorder.flush()
        self.assertEqual(self.recorder.sessions()[0]["surges"], 0)
        self.play(5000, 300, rpm=lambda i: 5000 if 100 <= i < 130 or i >= 200 else 3000)
        self.recorder.flush()
        self.assertEqual(self.recorder.sessions()[0]["surges"], 2)

    def test_menu_lines_are_spaced_but_messages_are_kept(self):
        self.play(1000, 11, app=0)
        self.play(1011, 1, app=0, note="fallo, con coma\ny salto")
        self.play(1012, 1, app=570, note="fallo, con coma\ny salto")
        self.recorder.flush()
        text = self.recorder.path.read_text()
        self.assertEqual(text.count("fallo"), 1)
        self.assertEqual(sum(line.startswith("10") for line in text.splitlines()), 5)

    def test_disk_use_is_bounded(self):
        with patch.object(record, "FILE_LIMIT", 5000):
            self.play(1000, 1200)
            self.recorder.flush()
        files = sorted(path.name for path in self.recorder.path.parent.iterdir())
        self.assertEqual(files, ["partidas.csv", "partidas.old.csv"])
        self.assertLess(sum(p.stat().st_size for p in self.recorder.path.parent.iterdir()), 25000)
        self.assertEqual(len(self.recorder.sessions()), 1)   # both files read as one session

    def test_damaged_lines_and_lost_sensors_are_skipped(self):
        self.play(1000, 100)
        self.recorder.flush()
        with self.recorder.path.open("a") as file:
            file.write("1100,570,,70,4000\n1101,57")
        self.assertEqual(self.recorder.sessions()[0]["average"], 70)
        self.assertEqual(Recorder(self.dir / "none.csv").sessions(), [])

    def test_export_replaces_one_readable_file(self):
        folder = self.dir / "Downloads"
        folder.mkdir()
        self.play(1000, 70, config={**DEFAULTS, "mode": "custom"})
        self.recorder.flush()
        for _ in range(2):
            path = Path(self.recorder.export(downloads(self.dir), about("Deck", "1", "{}", ["línea"])))
        text = path.read_text(encoding="utf8")
        self.assertEqual([p.name for p in folder.iterdir()], ["CoreSense-partidas.csv"])
        self.assertTrue(text.startswith("# CoreSense 1 · Deck"))
        self.assertIn("# journal línea\ntime,app,cpu", text)
        self.assertIn("custom:30-70-8-60", text)
        self.assertEqual(path.stat().st_mode & 0o777, 0o644)

    def test_downloads_falls_back_to_the_home_folder(self):
        self.assertEqual(downloads(self.dir), self.dir)


if __name__ == "__main__":
    unittest.main()
