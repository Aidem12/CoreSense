import asyncio
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "py_modules"))
from coresense import platform_control


class IntegrationSafetyTests(unittest.IsolatedAsyncioTestCase):
    async def test_first_panel_read_never_starts_a_handover(self):
        with tempfile.TemporaryDirectory() as tmp:
            decky = ModuleType("decky")
            decky.DECKY_PLUGIN_SETTINGS_DIR = tmp
            decky.DECKY_PLUGIN_LOG_DIR = tmp
            spec = importlib.util.spec_from_file_location("monitor_only_plugin", ROOT / "main.py")
            module = importlib.util.module_from_spec(spec)
            with patch.dict(sys.modules, {"decky": decky}):
                spec.loader.exec_module(module)
            sampled = asyncio.Event()
            snapshot = {"cpu": 57, "gpu": 58, "rpm": 2100}
            hw = Mock(model="Steam Deck LCD")
            def sample():
                sampled.set()
                return snapshot
            hw.sample.side_effect = sample
            with patch.object(module, "Hardware", return_value=hw), patch.object(module, "available", return_value=""), \
                 patch.object(module.Session, "begin") as begin, patch("coresense.session.ctl") as ctl:
                plugin = module.Plugin()
                await plugin._main()
                sampled.clear()
                try:
                    await asyncio.wait_for(sampled.wait(), 2)
                    state = await plugin.get_state()
                    self.assertEqual(state["history"][-1]["rpm"], 2100)
                    self.assertFalse(state["enabled"])
                finally:
                    await plugin._unload()
                begin.assert_not_called()
                ctl.assert_not_called()

    def test_availability_uses_one_systemctl_call(self):
        pc = platform_control
        native = {"ActiveState": "active", "SubState": "running", "DropInPaths": "", "NeedDaemonReload": "no",
                  "FragmentPath": "/usr/lib/systemd/system/" + pc.NATIVE}
        idle = {**native, "ActiveState": "inactive", "SubState": "dead", "FragmentPath": ""}
        script = "7568c994d3213f3741c702994f846fd5a9bfee5317aaaf2a2f5b6e175e958a53"
        hashes = {pc.SCRIPT: script, pc.PROFILES["Jupiter"]: pc.PROFILE_B["Jupiter"],
                  pc.PROFILES["Galileo"]: pc.PROFILE_B["Galileo"], Path(native["FragmentPath"]): pc.UNIT_B}
        hw = Mock(board="Jupiter")
        hw.sample.return_value = {"cpu": 60, "gpu": 60, "rpm": 3000}

        def check(first=native, last=idle, cut=0):
            blocks = [first, *[idle] * (len(pc.OTHERS) - 1), last]
            text = "\n\n".join("\n".join(f"{k}={v}" for k, v in b.items()) for b in blocks[cut:])
            with patch.object(pc.subprocess, "run", return_value=Mock(returncode=0, stdout=text)) as run, \
                 patch.object(pc, "digest", side_effect=hashes.get), patch.object(pc.os, "geteuid", return_value=0), \
                 patch.object(pc.Path, "is_dir", return_value=True):
                reason = pc.available(hw)
            self.assertEqual(run.call_count, 1)
            return reason

        self.assertEqual(check(), "")
        self.assertEqual(check({**native, "DropInPaths": "/etc/x.conf"}), pc.NO_VERSION)
        self.assertIn("Activa el control", check({**native, "ActiveState": "inactive"}))
        self.assertIn("en uso", check(last={**idle, "ActiveState": "active"}))
        self.assertIn("No se pudo", check(last={**idle, "ActiveState": "maintenance"}))
        with self.assertRaises(RuntimeError):
            check(cut=1)
        hw.board = "Galileo"
        self.assertEqual(check(), "")
        hashes[pc.PROFILES["Galileo"]] = pc.PROFILE_A["Galileo"]    # from another Valve release
        self.assertEqual(check(), pc.NO_VERSION)
        hw.board = "Fremont"
        self.assertEqual(check(), pc.NO_VERSION)

    def test_host_systemctl_uses_an_isolated_system_bus_environment(self):
        with patch.dict(os.environ, {"LD_LIBRARY_PATH": "/steam/lib", "DBUS_SYSTEM_BUS_ADDRESS": "invalid"}), \
             patch.object(platform_control.subprocess, "run", return_value=Mock(returncode=0, stdout="active")) as run:
            self.assertEqual(platform_control.ctl("is-active", platform_control.NATIVE), "active")
            self.assertEqual(run.call_args.args[0][:2], ["/usr/bin/systemctl", "--system"])
            env = run.call_args.kwargs["env"]
            self.assertNotIn("LD_LIBRARY_PATH", env)
            self.assertNotIn("DBUS_SYSTEM_BUS_ADDRESS", env)
            self.assertEqual(env["PATH"], "/usr/bin:/bin")
