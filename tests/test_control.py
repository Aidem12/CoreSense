import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
from coresense.control import (
    DEFAULTS, DOWN_RATE, FLOOR, UP_RATE, FanCurve, MAX_RPM, MIN_RPM, curve_percent, curve_rpm,
    curve_start, outer_slope, saved_settings, settings,
)
from coresense.platform_control import valid_lease

# The range used on the Deck report: 60–75 °C.
DECK = {"low": 60, "high": 75, "min_speed": 30, "max_speed": 80, "spike": 8, "outer_angle": 60}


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


def settle(curve_config, watts, start_temp=60, start_rpm=7300, seconds=900):
    plant = Plant(start_temp, watts)
    ctl = FanCurve()
    rpm = start_rpm
    temps = []
    for t in range(seconds):
        temp = plant.step(max(rpm, 1))
        rpm = ctl.update(temp, temp - 1, int(rpm), curve_config, t)
        temps.append(temp)
    return temps, rpm


class SettingsTests(unittest.TestCase):
    def test_validation(self):
        self.assertEqual(settings(dict(DEFAULTS)), DEFAULTS)
        for patch in ({"low": 40}, {"high": 62}, {"high": 86}, {"min_speed": 20}, {"max_speed": 25},
                      {"max_speed": 101}, {"low": True}, {"min_speed": 50.5},
                      {"spike": 21}, {"spike": -1}, {"spike": "8"},
                      {"outer_angle": 44}, {"outer_angle": 86}, {"outer_angle": 60.0}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                settings({**DEFAULTS, **patch})

    def test_previous_formats(self):
        self.assertEqual(saved_settings({"low": 64, "high": 74}),
                         {**DEFAULTS, "low": 64, "high": 74})
        self.assertEqual(saved_settings({"target": 63, "limit": 70}), DEFAULTS)
        four = {"low": 62, "high": 76, "min_speed": 35, "max_speed": 85}
        self.assertEqual(saved_settings(four), {**DEFAULTS, **four})
        self.assertEqual(saved_settings("broken"), DEFAULTS)


class CurveTests(unittest.TestCase):
    def test_curve_points(self):
        self.assertEqual(curve_rpm(60, DECK), MIN_RPM)        # 30 % = 2190, raised to the floor
        self.assertAlmostEqual(curve_rpm(67.5, DECK), 0.55 * MAX_RPM)
        self.assertAlmostEqual(curve_rpm(75, DECK), 0.80 * MAX_RPM)
        slope = outer_slope(DECK)                            # 60° on the chart: ~6.9 % per °C
        self.assertAlmostEqual(slope, 6.93, places=2)
        self.assertAlmostEqual(curve_rpm(77, DECK), (80 + 2 * slope) / 100 * MAX_RPM)
        self.assertEqual(curve_rpm(78, DECK), MAX_RPM)
        self.assertEqual(curve_rpm(90, DECK), MAX_RPM)

    def test_three_parts_steeper_outside_the_range(self):
        config = {**DECK, "min_speed": 50}
        inside = (config["max_speed"] - config["min_speed"]) / (config["high"] - config["low"])
        below = curve_percent(59, config) - curve_percent(58, config)
        above = curve_percent(76, config) - curve_percent(75, config)
        self.assertGreater(below, 2 * inside)
        self.assertGreater(above, 2 * inside)
        self.assertAlmostEqual(curve_percent(curve_start(config), config), FLOOR)
        self.assertLess(curve_start(config), 58)
        steeper = {**config, "outer_angle": 80}
        self.assertGreater(curve_start(steeper), curve_start(config))
        self.assertGreater(curve_percent(76, steeper), curve_percent(76, config))
        self.assertEqual(curve_start(DECK), DECK["low"])   # 30 % is already the floor

    def test_lower_part_slows_down_then_valve_decides(self):
        config = {**DECK, "min_speed": 50, "spike": 0}
        ctl = FanCurve()
        for t in range(60):
            rpm = ctl.update(60, 58, 3650, config, t)
        self.assertAlmostEqual(rpm, 0.5 * MAX_RPM, delta=60)
        for t in range(60, 90):
            rpm = ctl.update(58.5, 58, 3650, config, t)
        self.assertAlmostEqual(rpm, curve_rpm(58.5, config), delta=150)
        self.assertLess(rpm, 0.5 * MAX_RPM - 500)
        for t in range(90, 150):
            rpm = ctl.update(curve_start(config) - 5, 50, 2300, config, t)
        self.assertEqual(rpm, 0)

    def test_full_speed_only_past_the_maximum(self):
        # Deck report: 6000–7000 RPM at 68–70 °C with a 60–75 °C range.
        for temp in (68, 70, 74):
            self.assertLess(curve_rpm(temp, DECK), 0.8 * MAX_RPM + 1)
        self.assertLess(curve_rpm(70, DECK), 5000)

    def test_below_the_range_valve_decides_with_hysteresis(self):
        ctl = FanCurve()
        self.assertEqual(ctl.update(45, 48, 0, DECK, 0), 0)
        for t in range(1, 6):  # still inside the spike filter: Valve keeps deciding
            self.assertEqual(ctl.update(62, 62, 2500, DECK, t), 0)
        for t in range(6, 15):
            rpm = ctl.update(62, 62, 2500, DECK, t)
        self.assertGreaterEqual(rpm, MIN_RPM)
        # Back just under the minimum: keeps the curve (no on/off pulsing) ...
        for t in range(15, 40):
            rpm = ctl.update(58.5, 58.5, 2500, DECK, t)
        self.assertGreaterEqual(rpm, MIN_RPM)
        # ... and releases once clearly below it.
        for t in range(40, 70):
            rpm = ctl.update(50, 50, 2500, DECK, t)
        self.assertEqual(rpm, 0)

    def test_rate_limits_and_deadband(self):
        ctl = FanCurve()
        first = ctl.update(70, 70, 7000, DECK, 0)  # starts from the fan's current speed
        self.assertEqual(first, 7000 - DOWN_RATE)
        self.assertEqual(ctl.update(70, 70, 7000, DECK, 1), 7000 - 2 * DOWN_RATE)
        ctl = FanCurve()
        first = ctl.update(62, 62, 2200, DECK, 0)
        second = ctl.update(80, 80, 2200, DECK, 1)  # smoothed rise, then capped rate
        self.assertLessEqual(second - first, 1200)
        steady = FanCurve()
        values = [steady.update(67 + (t % 2) * 0.6, 67, 4000, DECK, t) for t in range(60)]
        self.assertLessEqual(max(values[20:]) - min(values[20:]), 300)  # no pulsing on noise

    def test_brief_spike_is_ignored(self):
        # Deck report: opening Chrome took the CPU to 70 °C for a few seconds.
        ctl = FanCurve()
        values = [ctl.update(t_cpu, 52, 2400, DECK, t)
                  for t, t_cpu in enumerate([62] * 10 + [70] * 5 + [62] * 10)]
        self.assertLessEqual(max(values), min(values) + DOWN_RATE)
        unfiltered = FanCurve()
        no_filter = {**DECK, "spike": 0}
        raw = [unfiltered.update(t_cpu, 52, 2400, no_filter, t)
               for t, t_cpu in enumerate([62] * 10 + [70] * 5 + [62] * 10)]
        self.assertGreater(max(raw), max(values) + 500)

    def test_sustained_rise_counts_after_the_filter(self):
        ctl = FanCurve()
        values = [ctl.update(70, 60, 2400, DECK, t) for t in range(30)]
        self.assertGreater(values[-1], curve_rpm(69, DECK))

    def test_past_the_full_speed_point_counts_at_once(self):
        ctl = FanCurve()
        ctl.update(62, 60, 2400, DECK, 0)
        self.assertGreater(ctl.update(82, 60, 2400, DECK, 1), 2400 + 500)

    def test_follows_the_hottest_chip(self):
        ctl = FanCurve()
        config = {**DECK, "spike": 0}
        for t in range(60):
            rpm = ctl.update(64, 70, 2400, config, t)
        self.assertAlmostEqual(rpm, curve_rpm(70, config), delta=60)

    def test_past_the_maximum_climbs_progressively(self):
        ctl = FanCurve()
        config = {**DECK, "spike": 0}
        for t in range(40):
            rpm = ctl.update(75, 70, 5000, config, t)
        self.assertAlmostEqual(rpm, 0.8 * MAX_RPM, delta=60)
        steps = [ctl.update(76.5, 70, 5840, config, t) for t in range(40, 50)]
        increases = [b - a for a, b in zip([rpm] + steps, steps)]
        self.assertTrue(all(0 <= step <= UP_RATE for step in increases))
        self.assertAlmostEqual(steps[-1], curve_rpm(76.5, config), delta=60)
        self.assertLess(steps[-1], MAX_RPM)

    def test_settles_on_the_curve_without_oscillating(self):
        temps, rpm = settle(DECK, watts=15)
        last = temps[-300:]
        self.assertLess(max(last) - min(last), 1.0)
        self.assertLess(max(last), DECK["high"])
        self.assertAlmostEqual(rpm, curve_rpm(last[-1], DECK), delta=150)
        self.assertLess(rpm, 0.8 * MAX_RPM)

    def test_heavy_load_uses_full_speed_past_the_maximum(self):
        temps, rpm = settle(DECK, watts=40, start_rpm=3000)
        self.assertGreater(temps[-1], DECK["high"])
        self.assertGreater(rpm, 0.8 * MAX_RPM)

    def test_invalid_telemetry_and_gaps(self):
        for bad in (None, -1, float("nan"), 115):
            with self.assertRaises(ValueError):
                FanCurve().update(bad, 63, 3000, DEFAULTS, 0)
        ctl = FanCurve()
        ctl.update(63, 63, 3000, DEFAULTS, 1)
        with self.assertRaises(ValueError):
            ctl.update(63, 63, 3000, DEFAULTS, 12)

    def test_lease_rejects_stale_future_and_previous_sessions(self):
        lease = {"session": "a", "time": 10}
        self.assertTrue(valid_lease(lease, "a", 15))
        for key, now in [("b", 15), ("a", 9), ("a", 18), (None, 15)]:
            self.assertFalse(valid_lease(lease, key, now))
