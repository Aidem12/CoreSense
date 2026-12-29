"""The backend keeps the user's choice: interruptions are recovered without the panel."""
import asyncio
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "py_modules"))


class FakeSession:
    def __init__(self, *_):
        self.key = None
        self.confirmed = False
        self.begins = 0
        self.fail_tick = None
        self.hold = 4000

    def begin(self, hw, config, app=0, hint=None):
        self.begins += 1
        self.key = f"s{self.begins}"
        self.confirmed = True

    def tick(self, config, app=0, hint=None):
        self.last_config = config
        self.last_hint = hint
        if self.fail_tick:
            raise RuntimeError(self.fail_tick)
        return {"floor": 3000, "app": app, "hold": self.hold, "full": False}

    def end(self):
        self.key = None
        self.confirmed = False


class PluginControlTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        decky = ModuleType("decky")
        decky.DECKY_PLUGIN_SETTINGS_DIR = tmp.name
        decky.DECKY_PLUGIN_LOG_DIR = str(self.dir / "log")
        decky.DECKY_USER_HOME = tmp.name
        decky.emit = AsyncMock()
        self.emit = decky.emit
        spec = importlib.util.spec_from_file_location("coresense_plugin", ROOT / "main.py")
        self.module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"decky": decky}):
            spec.loader.exec_module(self.module)
        hw = Mock(model="Steam Deck LCD")
        hw.sample.return_value = {"cpu": 60, "gpu": 61, "rpm": 3000}
        hw.fault_free.return_value = True
        hw.tdp.return_value = 15
        hw.power.return_value = 12.5
        self.available = Mock(return_value="")
        self.native = Mock(return_value=True)
        self.running = Mock(return_value=0)
        for name, value in (("Hardware", Mock(return_value=hw)), ("Session", FakeSession),
                            ("available", self.available), ("native_active", self.native),
                            ("BACKOFF", (0,)), ("running_app", self.running)):
            patcher = patch.object(self.module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.plugin = self.module.Plugin()

    async def start(self):
        await self.plugin._main()
        self.plugin.task.cancel()  # drive the loop by hand
        self.plugin.overlay.sync = Mock(return_value=False)

    async def test_steam_takeover_is_explained_and_recovered(self):
        await self.start()
        await self.plugin.set_enabled(True)
        session = self.plugin.session
        self.assertEqual(session.key, "s1")
        session.fail_tick = "Se perdió la respuesta del controlador"
        async with self.plugin.lock:
            try:
                await self.plugin._step()
            except RuntimeError as exc:
                await self.plugin._lost(str(exc))
        state = await self.plugin.get_state()
        self.assertTrue(state["wanted"])  # the toggle stays on
        self.assertFalse(state["enabled"])
        self.assertIn("SteamOS retomó", state["last_stop"])
        self.assertEqual(state["error"], "")
        session.fail_tick = None
        self.plugin.next_probe = 0
        async with self.plugin.lock:
            await self.plugin._step()
        self.assertEqual(session.key, "s2")

    async def test_waking_up_is_not_reported_as_a_failure(self):
        await self.start()
        await self.plugin.set_enabled(True)
        session = self.plugin.session
        with patch.object(session, "tick", side_effect=self.module.Suspended("suspensión")), \
                patch.object(self.module.asyncio, "sleep", side_effect=asyncio.CancelledError):
            with self.assertRaises(asyncio.CancelledError):
                await self.plugin._loop()
        state = await self.plugin.get_state()
        self.assertFalse(state["enabled"])
        self.assertEqual((state["wanted"], state["error"], state["last_stop"], state["retry_in"]), (True, "", "", 0))
        self.assertEqual(self.plugin.failures, 0)
        self.plugin.next_probe = 0
        async with self.plugin.lock:
            await self.plugin._step()
        self.assertEqual(session.key, "s2")

    async def test_waits_while_recovery_is_busy(self):
        await self.start()
        self.available.return_value = "Hay un servicio de ventilación o recuperación en uso."
        await self.plugin.set_enabled(True)
        self.assertIsNone(self.plugin.session.key)
        self.assertTrue((await self.plugin.get_state())["wanted"])
        self.available.return_value = ""
        self.plugin.next_probe = 0
        async with self.plugin.lock:
            await self.plugin._step()
        self.assertEqual(self.plugin.session.key, "s1")

    async def test_auto_start_preference(self):
        (self.dir / "preferences.json").write_text('{"auto_start": true}')
        await self.start()
        async with self.plugin.lock:
            await self.plugin._step()
        self.assertEqual(self.plugin.session.key, "s1")

    async def test_off_and_recover_stop_wanting(self):
        await self.start()
        await self.plugin.set_enabled(True)
        self.assertTrue(await self.plugin.recover())
        self.assertFalse(self.plugin.wanted)
        self.assertIsNone(self.plugin.session.key)
        with patch.object(self.module, "force_restore", return_value=False):
            self.assertFalse(await self.plugin.recover())

    async def test_permanent_reason_marks_unsupported(self):
        await self.start()
        self.plugin.reason = self.module.PERMANENT[0]
        self.assertFalse((await self.plugin.get_state())["supported"])

    async def test_game_profile_is_used_while_the_game_runs(self):
        await self.start()
        await self.plugin.set_enabled(True)
        with self.assertRaises(ValueError):
            await self.plugin.set_profile(True)   # no game running yet
        self.running.return_value = 570
        self.plugin.next_app_check = 0
        async with self.plugin.lock:
            await self.plugin._step()
        await self.plugin.set_profile(True)
        before = self.plugin.book
        quiet = {**self.plugin.effective(), "low": 66, "high": 74, "mode": "silent"}
        await self.plugin.save_settings(quiet)    # edits the game's curve, not the global one
        self.assertEqual(self.plugin.book, before)
        async with self.plugin.lock:
            await self.plugin._step()
        self.assertEqual(self.plugin.session.last_config, quiet)
        state = await self.plugin.get_state()
        self.assertTrue(state["has_profile"])
        self.assertEqual(state["profiles"], [570])
        self.assertEqual(state["settings"], quiet)
        self.assertIn("570", (self.dir / "profiles.json").read_text())
        # Game closed: back to the global curve, profile kept for next time.
        self.running.return_value = 0
        self.plugin.next_app_check = 0
        async with self.plugin.lock:
            await self.plugin._step()
        self.assertEqual(self.plugin.session.last_config, self.module.defaults("normal"))
        await self.plugin.delete_profile(570)
        self.assertEqual((await self.plugin.get_state())["profiles"], [])

    async def test_state_does_not_wait_for_a_slow_step(self):
        await self.start()
        async with self.plugin.lock:
            state = await asyncio.wait_for(self.plugin.get_state(), 0.5)
        self.assertEqual(set(state["modes"]), {"silent", "normal", "loud", "beta"})

    async def test_remembers_the_speed_each_game_needed(self):
        await self.start()
        await self.plugin.set_enabled(True)

        async def step(app):
            self.running.return_value = app
            self.plugin.next_app_check = 0
            async with self.plugin.lock:
                await self.plugin._step()

        await step(570)
        self.assertIsNone(self.plugin.session.last_hint)
        await step(0)                              # closed too soon: nothing learned
        self.assertFalse((self.dir / "learned.json").exists())
        await step(570)
        self.plugin.app_since -= self.module.LEARN_AFTER
        self.plugin.session.hold = 4600
        await step(570)
        await step(0)
        self.assertIsNone(self.plugin.session.last_hint)
        await step(570)
        self.assertEqual(self.plugin.session.last_hint, 4600)

    async def test_games_are_recorded_and_exported(self):
        await self.start()
        await self.plugin._record()                # nothing running: nothing recorded
        self.assertEqual(self.plugin.recorder.pending, [])
        self.plugin.app = 570
        with patch.object(self.module.time, "time", side_effect=range(1000, 1090)):
            for _ in range(90):
                await self.plugin._record()
        games = await self.plugin.get_games()
        self.assertEqual([(game["app"], game["mode"]) for game in games], [(570, None)])
        with patch.object(self.module, "journal", return_value=["mensaje"]):
            path = Path(await self.plugin.export_games())
        self.assertIn("# journal mensaje", path.read_text(encoding="utf8"))

    async def test_the_record_can_be_turned_off(self):
        await self.start()
        self.plugin.app = 570
        self.assertTrue(self.plugin.prefs["record"])     # on unless the user says otherwise
        await self.plugin.save_preferences({**self.plugin.prefs, "record": False})
        await self.plugin._record()
        self.assertEqual(self.plugin.recorder.pending, [])
        await self.plugin.save_preferences({**self.plugin.prefs, "record": True})
        await self.plugin._record()
        self.assertEqual(len(self.plugin.recorder.pending), 1)

    async def test_a_record_that_cannot_be_written_does_not_stop_the_loop(self):
        await self.start()
        self.plugin.app = 570
        with patch.object(self.plugin.recorder, "add", return_value=True), \
                patch.object(self.plugin.recorder, "flush", side_effect=OSError("disco lleno")):
            await self.plugin._record()

    async def test_each_mode_keeps_its_own_values(self):
        await self.start()
        loud = {**self.module.defaults("loud"), "low": 50, "cap": 5500}
        await self.plugin.save_settings(loud, False)             # saved without using it
        state = await self.plugin.get_state()
        self.assertEqual(state["settings"], self.module.defaults("normal"))
        self.assertEqual(state["tuned"]["loud"], loud)
        self.assertEqual(state["tuned"]["silent"], state["defaults"]["silent"])
        await self.plugin.save_settings(state["tuned"]["loud"])
        self.assertEqual(self.plugin.effective(), loud)
        await self.start()                                       # and after a restart
        self.assertEqual(self.plugin.effective(), loud)
        await self.plugin.save_settings(self.module.defaults("loud"), False)   # back to the plugin's
        self.assertEqual(self.plugin.effective(), self.module.defaults("loud"))
        self.assertEqual(self.plugin.book["modes"], {})

    async def test_values_for_one_game_do_not_change_the_others(self):
        await self.start()
        self.plugin.app = 570
        await self.plugin.set_profile(True)
        await self.plugin.save_settings({**self.module.defaults("silent"), "cap": 4000})
        await self.plugin.save_settings({**self.module.defaults("loud"), "cap": 6800}, False)
        self.assertEqual(self.plugin.effective()["cap"], 4000)
        self.assertEqual(self.plugin.book["modes"], {})
        await self.start()
        self.plugin.app = 570
        self.assertEqual((await self.plugin.get_state())["tuned"]["loud"]["cap"], 6800)
        self.plugin.app = 0
        self.assertEqual(self.plugin.effective(), self.module.defaults("normal"))

    async def test_curve_saved_by_an_older_version_is_kept_as_custom(self):
        (self.dir / "settings.json").write_text(
            '{"low": 60, "high": 80, "min_speed": 40, "max_speed": 80, "spike": 8, "outer_angle": 60}')
        await self.start()
        settings = (await self.plugin.get_state())["settings"]
        self.assertEqual((settings["mode"], settings["low"], settings["high"], settings["min_speed"]),
                         ("custom", 60, 75, 40))

    async def test_notifies_the_curve_when_a_game_starts_and_closes(self):
        self.running.return_value = 99          # already running when Decky starts: no toast
        await self.start()
        await self.plugin.set_enabled(True)

        async def check(app):
            self.running.return_value = app
            self.plugin.next_app_check = 0
            async with self.plugin.lock:
                await self.plugin._step()

        await check(99)
        self.emit.assert_not_called()
        await check(570)
        low, high = 55, 75
        self.emit.assert_awaited_with("curve_changed", 570, 99, False, low, high, "normal")
        await self.plugin.set_profile(True)
        await self.plugin.save_settings({**self.plugin.effective(), "low": 50, "high": 70, "mode": "loud"})
        await check(0)
        self.emit.assert_awaited_with("curve_changed", 0, 570, False, low, high, "normal")
        await check(570)
        self.emit.assert_awaited_with("curve_changed", 570, 0, True, 50, 70, "loud")
        self.emit.reset_mock()
        await self.plugin.set_enabled(False)    # control off: the curve is not applied, no toast
        await check(0)
        self.emit.assert_not_called()
