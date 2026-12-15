import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
from thermal_guardian.control import AdaptiveFloor, DEFAULTS, MAX_RPM, MIN_RPM, settings
from thermal_guardian.platform_control import valid_lease


class ControlTests(unittest.TestCase):
    def test_settings_and_bad_combinations(self):
        self.assertEqual(settings({"target": 63, "limit": 70}), DEFAULTS)
        for target, limit in [(True, 70), (63, 65), (80, 86), (float("nan"), 80)]:
            with self.assertRaises(ValueError):
                settings({"target": target, "limit": limit})

    def test_hold_inside_band(self):
        ctl = AdaptiveFloor()
        result = [ctl.update(63, 65, 3200, DEFAULTS, i) for i in range(8)]
        self.assertEqual(result, [3200] * 8)

    def test_uses_hottest_and_limits_acceleration(self):
        ctl = AdaptiveFloor()
        first = ctl.update(60, 63, 2800, DEFAULTS, 0)
        second = ctl.update(60, 76, 2800, DEFAULTS, 1)
        self.assertEqual(second - first, 900)
        for t in range(2, 20):
            self.assertLessEqual(ctl.update(60, 76, 6000, DEFAULTS, t), MAX_RPM)
        self.assertEqual(ctl.rpm, MAX_RPM)

    def test_slow_quiet_reduction_and_floor(self):
        ctl = AdaptiveFloor()
        last = 5000
        for i in range(60):
            rpm = ctl.update(50, 50, last, DEFAULTS, i)
            self.assertTrue(0 <= last - rpm <= 180)
            last = rpm
        self.assertEqual(last, MIN_RPM)

    def test_gap_and_invalid_telemetry(self):
        for bad in (None, -1, float("nan"), 115):
            with self.assertRaises(ValueError):
                AdaptiveFloor().update(bad, 63, 3000, DEFAULTS, 0)
        ctl = AdaptiveFloor()
        ctl.update(63, 63, 3000, DEFAULTS, 1)
        with self.assertRaises(ValueError):
            ctl.update(63, 63, 3000, DEFAULTS, 12)

    def test_lease_rejects_stale_future_and_previous_sessions(self):
        lease = {"session": "a", "time": 10}
        self.assertTrue(valid_lease(lease, "a", 15))
        for key, now in [("b", 15), ("a", 9), ("a", 18), (None, 15)]:
            self.assertFalse(valid_lease(lease, key, now))
