import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
from coresense.control import DEFAULTS, saved_book
from coresense.games import Memory, load_profiles, running_app, save_profiles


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
        self.assertEqual(load_profiles(path), {"570": saved_book(DEFAULTS)})
        path.write_text('{"570": {"low": 1}, "abc": {}, "620": ' + __import__("json").dumps(DEFAULTS) + '}')
        self.assertEqual(load_profiles(path), {"620": saved_book(DEFAULTS)})
        older = {k: v for k, v in DEFAULTS.items() if k not in ("outer_angle", "mode")} | {"low": 58}
        path.write_text(__import__("json").dumps({"700": older}))
        self.assertEqual(load_profiles(path), {"700": saved_book({**DEFAULTS, "low": 58, "mode": "custom"})})
        path.write_text("{broken")
        self.assertEqual(load_profiles(path), {})

    def test_memory_of_the_speed_each_game_needs(self):
        path = self.root / "learned.json"
        memory = Memory(path)
        self.assertIsNone(memory.get(570, 68))
        memory.learn(570, 68.0, 4100)
        self.assertEqual(Memory(path).get(570, 68), 4100)
        self.assertIsNone(memory.get(570, 62))         # learned for another temperature
        self.assertIsNone(memory.get(570, None))       # custom curve: nothing to learn
        before = path.stat().st_mtime_ns
        memory.learn(570, 68.0, 4150)                  # not worth a write
        self.assertEqual(path.stat().st_mtime_ns, before)
        memory.learn(570, 68.0, 4500)
        self.assertEqual(memory.get(570, 68), 4500)
        for app, aim, rpm in ((0, 68, 4000), (620, None, 4000), (620, 68, None), (620, 68, 9000)):
            memory.learn(app, aim, rpm)
        self.assertEqual(list(memory.games), ["570"])
        for app in range(1, Memory.KEEP + 5):
            memory.learn(app, 68, 3000)
        self.assertEqual(len(memory.games), Memory.KEEP)
        path.write_text('{"570": {"rpm": "x", "aim": 60}, "a": 3}')
        self.assertEqual(Memory(path).games, {})
