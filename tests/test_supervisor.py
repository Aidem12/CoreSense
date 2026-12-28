import importlib.util
import os
import sys
import tempfile
import unittest
from contextlib import ExitStack
from threading import Lock
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "py_modules"))
from coresense.control import DEFAULTS, atomic_json
from coresense.platform_control import GUARD, NATIVE, RESTORE, TIMER, valid_lease
from coresense.session import Session

spec = importlib.util.spec_from_file_location("supervised_fan", ROOT / "systemd/agent.py")
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)


class SupervisorTests(unittest.TestCase):
    def assert_guard_blocks_second_write(self, *, before=None, during=None, error="Sesión"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        hw = Mock()
        hw.fan = Path(tmp.name).resolve()
        target = hw.fan / "fan1_target"
        target.touch()
        hw.sample.return_value = {"cpu": 62, "gpu": 64, "rpm": 3000}
        lease = {"session": "abc", "settings": DEFAULTS, "time": 5, "sleep_offset": 0}
        sim = SimpleNamespace(now=5, slept=0, lease=lease, second=False, target=target)
        lock = Lock()
        writes = []
        real_write = os.write

        def write(fd, data):
            self.assertTrue(lock.locked())
            writes.append(data)
            return real_write(fd, data)

        class FakeFan:
            max_speed = 7300
            fan_path = str(hw.fan)
            has_std_bios = True

            def set_speed(self, rpm):
                self.fc_speed = rpm
                with valve.open(target, "w", encoding="utf8") as f:
                    f.write(str(rpm))
                if sim.second and during:
                    during(sim)

        class FakeController:
            def __init__(self, **kwargs):
                self.fan = FakeFan()

            def loop_control(self):
                self.fan.set_speed(6900)
                sim.second = True
                sim.now += 1
                if before:
                    before(sim)
                self.fan.set_speed(2000)

        valve = SimpleNamespace(Fan=FakeFan, FanController=FakeController, DmiId=lambda: None)
        with ExitStack() as stack:
            def mock(obj, name, **kwargs):
                return stack.enter_context(patch.object(obj, name, **kwargs))

            mock(agent, "Hardware", return_value=hw)
            mock(agent, "boot", side_effect=lambda: sim.now)
            mock(agent.time, "monotonic", side_effect=lambda: sim.now - sim.slept)
            mock(agent, "receipt", side_effect=lambda name: lease.copy())
            mock(agent, "lease_lock", return_value=lock)
            stack.enter_context(patch.object(agent, "RUN", hw.fan))
            mock(agent, "load_valve", return_value=(valve, b"simulated: true"))
            mock(agent, "prop", side_effect=lambda unit, _: "active" if unit == TIMER else "inactive")
            mock(agent, "notify")
            mock(agent, "atomic_json")
            mock(agent.os, "write", side_effect=write)
            with self.assertRaisesRegex(RuntimeError, error):
                agent.run()
        self.assertEqual(writes, [b"6900"])

    def test_stock_demand_survives_and_stale_lease_stops_writes(self):
        self.assert_guard_blocks_second_write(before=lambda sim: setattr(sim, "now", 13))

    def test_valve_hysteresis_does_not_raise_the_learned_speed(self):
        """Valve keeps up to 700 RPM of excess on its own demand; CoreSense's is written as is."""
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            folder = Path(tmp).resolve()
            (folder / "fan1_target").touch()
            hw = Mock(fan=folder)
            hw.sample.return_value = {"cpu": 66, "gpu": 64, "rpm": 4000}
            clock = SimpleNamespace(now=5)
            lease = {"session": "abc", "settings": DEFAULTS, "app": 570, "hint": 4400, "sleep_offset": 0}
            commands, natives = [], []

            class Fan:
                max_speed, fan_path, has_std_bios, fc_speed = 7300, str(folder), True, 0

                def set_speed(self, rpm):
                    natives.append(rpm)
                    self.fc_speed = rpm + 700
                    with valve.open(folder / "fan1_target", "w", encoding="utf8") as file:
                        file.write(str(self.fc_speed))

            class Controller:
                def __init__(self, **_):
                    self.fan = Fan()

                def loop_control(self):
                    for _ in range(60):
                        clock.now += 1
                        self.fan.set_speed(2500)
                        commands.append(int((folder / "fan1_target").read_text()))

            valve = SimpleNamespace(Fan=Fan, FanController=Controller, DmiId=lambda: None)
            for name, kwargs in (("Hardware", {"return_value": hw}), ("boot", {"side_effect": lambda: clock.now}),
                                 ("receipt", {"side_effect": lambda _: {**lease, "time": clock.now}}),
                                 ("lease_lock", {"return_value": Lock()}), ("RUN", {"new": folder}),
                                 ("load_valve", {"return_value": (valve, b"x: 1")}), ("notify", {}),
                                 ("prop", {"side_effect": lambda unit, _: "active" if unit == TIMER else "inactive"})):
                stack.enter_context(patch.object(agent, name, **kwargs))
            stack.enter_context(patch.object(agent.time, "monotonic", side_effect=lambda: clock.now))
            status = stack.enter_context(patch.object(agent, "atomic_json"))
            agent.run()
            self.assertEqual(set(natives), {2500})
            report = status.call_args.args[1]
            self.assertEqual(commands[-1], report["floor"])
            self.assertEqual(report["command"], report["floor"])
            self.assertEqual((report["app"], report["full"]), (570, False))
            self.assertLess(report["hold"], 4400)       # cooler than the aim: it learns to need less
            self.assertTrue(all(value >= 3200 for value in commands))   # never below Valve

    def test_expiry_or_revocation_inside_native_setter_blocks_commit(self):
        for change in (lambda sim: setattr(sim, "now", 12), lambda sim: sim.lease.clear(),
                       lambda sim: setattr(sim, "slept", 1)):
            with self.subTest(change=change):
                self.assert_guard_blocks_second_write(during=change)

    def test_replaced_target_at_same_path_blocks_commit(self):
        def replace_target(sim):
            sim.target.rename(sim.target.with_suffix(".old"))
            sim.target.touch()

        self.assert_guard_blocks_second_write(during=replace_target, error="Cambió el ventilador")

    def test_handover_after_missing_sensor_waits_in_ec_mode(self):
        hw = Mock()
        hw.sample.return_value = {"cpu": None, "gpu": 64, "rpm": 3000}
        with patch.object(agent, "Hardware", return_value=hw), patch.object(agent, "release") as release, \
             patch.object(agent, "prop", return_value="inactive"), patch.object(agent, "ctl") as ctl:
            with self.assertRaises(RuntimeError):
                agent.restore()
            release.assert_called_once_with(hw)
            ctl.assert_not_called()

    def test_restore_starts_native_after_release(self):
        hw = Mock()
        hw.sample.return_value = {"cpu": 61, "gpu": 62, "rpm": 3000}
        with patch.object(agent, "Hardware", return_value=hw), patch.object(agent, "release") as release, \
             patch.object(agent, "prop", side_effect=["inactive", "inactive", "42", "running", "42"]), \
             patch.object(agent.time, "sleep"), patch.object(agent, "ctl") as ctl:
            agent.restore()
            release.assert_called_once_with(hw)
            ctl.assert_called_once_with("start", NATIVE)

    def test_restarting_native_process_is_not_a_confirmed_recovery(self):
        with patch.object(agent, "prop", side_effect=["inactive", "active", "42", "running", "43"]), \
             patch.object(agent.time, "sleep"), patch.object(agent, "ctl"), patch.object(agent, "release") as release:
            with self.assertRaisesRegex(RuntimeError, "no responde"):
                agent.restore()
            release.assert_not_called()

    def test_restore_waits_for_guard_to_stop_before_touching_ec(self):
        with patch.object(agent, "prop", return_value="deactivating"), patch.object(agent, "release") as release, \
             patch.object(agent, "ctl") as ctl:
            with self.assertRaisesRegex(RuntimeError, "parada"):
                agent.restore()
            release.assert_not_called()
            ctl.assert_not_called()

    def test_timer_is_confirmed_before_any_guard_job(self):
        for timer_state in ("waiting", "dead"):
            with self.subTest(timer_state=timer_state), tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
                runtime = Path(tmp)
                for mod in ("session", "platform_control"):
                    stack.enter_context(patch("coresense." + mod + ".RUN", runtime))
                for name, kw in (("lease_lock", {"return_value": Lock()}), ("private_dir", {}),
                                 ("boot", {"return_value": 5})):
                    stack.enter_context(patch("coresense.session." + name, **kw))
                properties = {(TIMER, "ActiveState"): "active", (TIMER, "SubState"): timer_state,
                              (NATIVE, "SubState"): "running"}
                stack.enter_context(patch("coresense.session.prop", side_effect=lambda u, p: properties[u, p]))
                session = Session(ROOT)
                stack.enter_context(patch.object(session, "prepare"))
                ctl = stack.enter_context(patch("coresense.session.ctl"))
                if timer_state == "dead":
                    with self.assertRaisesRegex(RuntimeError, "armar"):
                        session.begin(Mock(), DEFAULTS)
                    self.assertEqual([c.args for c in ctl.call_args_list], [("start", TIMER)])
                    self.assertFalse((runtime / "handover.json").exists())
                else:
                    session.begin(Mock(), DEFAULTS)
                    self.assertEqual([c.args for c in ctl.call_args_list],
                                     [("start", TIMER), ("start", "--no-block", GUARD)])
                    self.assertTrue((runtime / "handover.json").is_file())

    def test_cancel_before_execstart_is_recovered_without_decky_or_poststop(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            runtime = Path(tmp)
            atomic_json(runtime / "handover.json", {"session": "a"})
            atomic_json(runtime / "lease.json", {"session": "a", "time": 10, "sleep_offset": 0})
            stack.enter_context(patch.object(agent, "RUN", runtime))
            stack.enter_context(patch("coresense.platform_control.RUN", runtime))
            stack.enter_context(patch.object(agent, "lease_lock", return_value=Lock()))
            stack.enter_context(patch.object(agent, "boot", return_value=11))
            stack.enter_context(patch.object(agent, "prop", return_value="inactive"))
            ctl = stack.enter_context(patch.object(agent, "ctl"))
            recovery = stack.enter_context(patch.object(agent, "restore", side_effect=[RuntimeError("retry"), None]))
            with self.assertRaisesRegex(RuntimeError, "retry"):
                agent.reconcile()
            self.assertTrue((runtime / "handover.json").exists())
            ctl.assert_called_once_with("stop", GUARD)
            agent.reconcile()
            self.assertEqual(recovery.call_count, 2)
            self.assertFalse((runtime / "handover.json").exists())
            self.assertFalse((runtime / "lease.json").exists())
            self.assertEqual(ctl.call_args.args, ("stop", "--no-block", TIMER))

    def test_recovery_preflight_cannot_claim_hardware(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(agent, "RUN", Path(tmp)), \
             patch.object(agent, "prop", return_value="inactive"), patch.object(agent, "Hardware") as hw, \
             patch.object(agent, "ctl") as ctl:
            agent.reconcile()
            hw.assert_not_called()
            ctl.assert_not_called()

    def test_timer_leaves_healthy_active_session_alone(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            runtime = Path(tmp)
            stack.enter_context(patch.object(agent, "RUN", runtime))
            stack.enter_context(patch("coresense.platform_control.RUN", runtime))
            stack.enter_context(patch.object(agent, "lease_lock", return_value=Lock()))
            stack.enter_context(patch.object(agent, "boot", return_value=11))
            stack.enter_context(patch.object(agent.time, "monotonic", return_value=11))
            stack.enter_context(patch.object(agent, "prop", return_value="active"))
            ctl = stack.enter_context(patch.object(agent, "ctl"))
            atomic_json(runtime / "handover.json", {"session": "a"})
            atomic_json(runtime / "lease.json", {"session": "a", "time": 10, "sleep_offset": 0})
            agent.reconcile()
            ctl.assert_not_called()
            self.assertTrue((runtime / "handover.json").exists())

    def test_a_sleep_is_told_apart_from_a_controller_that_stopped_answering(self):
        from coresense.session import Suspended
        with tempfile.TemporaryDirectory() as directory:
            for awake, expected in ((100, Suspended), (130, RuntimeError)):   # 30 s later, asleep or not
                with patch("coresense.session.RUN", Path(directory)), patch("coresense.platform_control.RUN", Path(directory)), \
                     patch("coresense.session.boot", return_value=130), \
                     patch("coresense.platform_control.time.monotonic", return_value=awake):
                    session = Session(ROOT)
                    session.key, session.started, session.awake = "a", 100, {"sleep_offset": 0}
                    with self.assertRaises(RuntimeError) as caught:
                        session.tick(DEFAULTS)
                    self.assertIs(type(caught.exception), expected)

    def test_stop_revokes_lease_even_if_transient_job_is_cancelled(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = Path(directory)
            with patch("coresense.session.RUN", runtime), patch("coresense.platform_control.RUN", runtime), \
                 patch("coresense.session.ctl") as ctl, patch("coresense.session.boot", return_value=5), \
                 patch("coresense.platform_control.time.monotonic", return_value=5), \
                 patch("coresense.session.lease_lock", return_value=Lock()):
                session = Session(ROOT)
                session.key = "abc"
                atomic_json(runtime / "handover.json", {"session": "abc"})
                atomic_json(runtime / "lease.json", {"session": "abc", "time": 4, "settings": DEFAULTS, "sleep_offset": 0})
                session.heartbeat(DEFAULTS)
                from coresense.platform_control import receipt
                self.assertTrue(valid_lease(receipt("lease.json"), "abc", 6))
                session.end()
                self.assertFalse((runtime / "lease.json").exists())
                self.assertEqual([c.args for c in ctl.call_args_list],
                                 [("stop", "--no-block", GUARD), ("start", "--no-block", RESTORE)])
                session.key = "abc"
                for owner, stamp in [(None, 0), ("abc", -2), ("new", 5)]:
                    if owner:
                        atomic_json(runtime / "lease.json", {"session": owner, "time": stamp})
                    original = receipt("lease.json")
                    with self.subTest(owner=owner), self.assertRaises(RuntimeError):
                        session.heartbeat(DEFAULTS)
                    self.assertEqual(receipt("lease.json"), original)
                ctl.reset_mock()
                session.end()
                ctl.assert_not_called()
                self.assertEqual(receipt("lease.json")["session"], "new")
