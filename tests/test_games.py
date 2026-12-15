import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
from coresense.control import DEFAULTS
from coresense.games import load_profiles, running_app, save_profiles


class GamesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def process(self, pid, args, start):
        folder = self.root / str(pid)
        folder.mkdir()
        (folder / "cmdline").write_bytes(b"\0".join(args) + b"\0")
        fields = ["S"] + ["0"] * 18 + [str(start)]
        (folder / "stat").write_text(f"{pid} (x y) " + " ".join(fields) + "\n")

    def test_most_recent_steam_launch(self):
        self.process(10, [b"/usr/bin/steam"], 1)
        self.process(20, [b"/home/deck/.steam/ubuntu12_32/reaper", b"SteamLaunch", b"AppId=570", b"--"], 100)
        self.process(30, [b"/home/deck/.steam/ubuntu12_32/reaper", b"SteamLaunch", b"AppId=1245620", b"--"], 200)
        self.process(40, [b"bash", b"AppId=99"], 300)
        self.assertEqual(running_app(self.root), 1245620)

    def test_no_game(self):
        self.process(10, [b"/usr/bin/steam"], 1)
        self.assertEqual(running_app(self.root), 0)

    def test_profiles_round_trip_and_damaged_entries(self):
        path = self.root / "profiles.json"
        save_profiles(path, {"570": dict(DEFAULTS)})
        self.assertEqual(load_profiles(path), {"570": DEFAULTS})
        path.write_text('{"570": {"low": 1}, "abc": {}, "620": ' + __import__("json").dumps(DEFAULTS) + '}')
        self.assertEqual(load_profiles(path), {"620": DEFAULTS})
        older = {k: v for k, v in DEFAULTS.items() if k != "outer_angle"} | {"low": 55}
        path.write_text(__import__("json").dumps({"700": older}))
        self.assertEqual(load_profiles(path), {"700": {**DEFAULTS, "low": 55}})
        path.write_text("{broken")
        self.assertEqual(load_profiles(path), {})
