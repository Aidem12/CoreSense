import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "py_modules"))
from coresense.hardware import Hardware

spec = importlib.util.spec_from_file_location("coresense_agent", ROOT / "systemd/agent.py")
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)


class SensorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.os_release = self.file("os-release", 'ID=steamos')
        for key, value in {"sys_vendor": "Valve", "board_name": "Jupiter", "bios_version": "F7A0131"}.items():
            self.file("class/dmi/id/" + key, value)
        for idx, name, leaf, value in [(17, "jupiter", "fan1_input", "3900"),
                                       (22, "amdgpu", "temp1_input", "64000"),
                                       (44, "acpitz", "temp1_input", "62000")]:
            self.file(f"class/hwmon/hwmon{idx}/name", name)
            self.file(f"class/hwmon/hwmon{idx}/{leaf}", value)
        self.fan = self.file("class/hwmon/hwmon17/fan1_target", "3900")

    def file(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
        return path

    def board(self, name, bios):
        self.file("class/dmi/id/board_name", name)
        self.file("class/dmi/id/bios_version", bios)

    def hw(self):
        return Hardware(self.root, self.os_release)

    def test_dynamic_paths_and_units(self):
        self.assertEqual(self.hw().sample(), {"cpu": 62, "gpu": 64, "rpm": 3900})
        self.assertEqual(self.hw().model, "Steam Deck LCD")

    def test_missing_and_ambiguous_inputs(self):
        self.file("class/hwmon/hwmon22/temp1_input", "bad")
        self.file("class/hwmon/hwmon12/name", "steamdeck_hwmon")
        self.assertEqual(self.hw().sample(), {"cpu": 62, "gpu": None, "rpm": None})

    @patch("coresense.hardware.platform.system", return_value="Linux")
    def test_recovery_releases_only_supported_boards(self, _):
        agent.release(self.hw())
        self.assertEqual(self.fan.read_text().strip(), "0")
        self.board("Galileo", "F7G0112")
        self.fan.write_text("3000")
        agent.release(self.hw())
        self.assertEqual(self.fan.read_text().strip(), "0")
        self.assertEqual(self.hw().model, "Steam Deck OLED")
        for board, bios in [("Jupiter", "F7A0105"), ("Galileo", "F7G0006"), ("Galileo", "F7A0131"),
                            ("Jupiter", "F7G0112"), ("Fremont", "F7F0100"), ("", "")]:
            self.board(board, bios)
            self.fan.write_text("3000")
            with self.assertRaises(RuntimeError):
                agent.release(self.hw())
            self.assertEqual(self.fan.read_text(), "3000")

    @patch("coresense.hardware.platform.system", return_value="Windows")
    def test_no_windows_writes(self, _):
        with self.assertRaises(RuntimeError):
            agent.release(self.hw())
        self.assertEqual(self.fan.read_text(), "3900")

    def test_tachometer_fault(self):
        self.file("class/hwmon/hwmon17/fan1_fault", "1")
        self.assertFalse(self.hw().fault_free())
