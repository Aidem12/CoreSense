import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
from coresense.control import AdaptiveFloor, DEFAULTS, MAX_RPM, MIN_RPM, middle, settings
from coresense.platform_control import valid_lease


class Plant:
    """Simple APU model: steady temperature falls with fan speed, 20 s time constant."""
    def __init__(self, temp, watts):
        self.temp = temp
        self.watts = watts

    def steady(self, rpm):
        return 30 + self.watts * 30 / (8 + rpm / 500)

    def step(self, rpm, dt=1.0):
        self.temp += (self.steady(rpm) - self.temp) * dt / 20
        return self.temp


class ControlTests(unittest.TestCase):
    def test_settings_and_bad_combinations(self):
        self.assertEqual(settings({"low": 60, "high": 72}), DEFAULTS)
        self.assertEqual(middle({"low": 72, "high": 80}), 76)
        for low, high in [(True, 70), (63, 66), (80, 86), (40, 60), (float("nan"), 80)]:
            with self.subTest(low=low, high=high), self.assertRaises(ValueError):
                settings({"low": low, "high": high})
        with self.assertRaises(ValueError):
            settings({"target": 63, "limit": 70})  # previous format

    def test_hold_near_the_middle(self):
        ctl = AdaptiveFloor()
        result = [ctl.update(65.5, 66.5, 3200, DEFAULTS, i) for i in range(8)]
        self.assertEqual(result, [3200] * 8)

    def test_uses_hottest_and_limits_acceleration(self):
        ctl = AdaptiveFloor()
        first = ctl.update(60, 63, 2800, DEFAULTS, 0)
        second = ctl.update(60, 76, 2800, DEFAULTS, 1)
        self.assertEqual(second - first, 900)
        for t in range(2, 20):
            self.assertLessEqual(ctl.update(60, 76, 6000, DEFAULTS, t), MAX_RPM)
        self.assertEqual(ctl.rpm, MAX_RPM)

    def test_below_minimum_slows_down_to_the_floor(self):
        ctl = AdaptiveFloor()
        last = 5000
        for i in range(80):
            rpm = ctl.update(50, 50, last, DEFAULTS, i)
            self.assertTrue(0 <= last - rpm <= 180)
            last = rpm
        self.assertEqual(last, MIN_RPM)

    def test_inside_range_but_cool_searches_a_lower_speed(self):
        ctl = AdaptiveFloor()
        last = 7300
        for i in range(30):
            rpm = ctl.update(62, 63, last, DEFAULTS, i)
            self.assertTrue(0 <= last - rpm <= 60)  # gentle
            last = rpm
        self.assertLess(last, 7300 - 500)

    def test_settles_at_a_lower_speed_that_holds_the_middle(self):
        # From the Deck report: fan pinned at ~7300 RPM while the game sat inside the range.
        plant = Plant(temp=60, watts=15)
        ctl = AdaptiveFloor()
        rpm = 7300
        temps = []
        for t in range(900):
            temp = plant.step(rpm)
            rpm = ctl.update(temp, temp - 1, int(rpm), DEFAULTS, t)
            temps.append(temp)
        last = temps[-300:]
        self.assertLess(rpm, 6500)
        self.assertLess(max(last), DEFAULTS["high"])
        self.assertLess(abs(sum(last) / len(last) - middle(DEFAULTS)), 2.5)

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
