import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))
from coresense.control import (
    CEILING, CUSTOM_UP, DEFAULTS, EASE_DOWN, FLOOR, FULL_UP, FanCurve, LANDING, MAX_RPM, MIN_RPM, MODES, aim, cap,
    curve_percent, curve_rpm, curve_start, defaults, mode_settings, outer_slope, saved_book, saved_settings, settings,
)
from coresense.platform_control import valid_lease

CUSTOM = {**DEFAULTS, "mode": "custom", "low": 60, "high": 75, "min_speed": 30, "max_speed": 70}
ADAPTIVE = {name: defaults(name) for name in MODES}


def valve(temp):
    """Valve's LCD curve."""
    return 0 if temp < 55 else min(MAX_RPM, 2.286 * temp ** 2 - 188.6 * temp + 5457)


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


def play(config, watts, seconds=900, temp=55, rpm=2200, hint=None, noise=0.0):
    """Play a game for a while. Returns temperatures, fan speeds and the controller."""
    plant, ctl, rnd = Plant(temp, watts), FanCurve(), random.Random(3)
    temps, speeds = [], []
    for t in range(seconds):
        temp = plant.step(max(rpm, 1))
        seen = temp + rnd.gauss(0, noise)
        rpm = max(1500, valve(seen), ctl.update(seen, seen - 1, int(rpm), config, t, valve(seen), 7, hint))
        temps.append(temp)
        speeds.append(rpm)
    return temps, speeds, ctl


def hold(ctl, temp, config, start, seconds, rpm=2400):
    for t in range(start, start + seconds):
        out = ctl.update(temp, temp - 2, rpm, config, t)
    return out


class SettingsTests(unittest.TestCase):
    def test_validation(self):
        self.assertEqual(settings(dict(DEFAULTS)), DEFAULTS)
        for patch in ({"mode": "turbo"}, {"mode": None}, {"low": 40}, {"low": 71}, {"high": 59}, {"high": 76},
                      {"min_speed": 20}, {"max_speed": 25}, {"max_speed": 101}, {"low": True},
                      {"min_speed": 50.5}, {"spike": 21}, {"spike": -1}, {"spike": "8"},
                      {"outer_angle": 44}, {"outer_angle": 86}, {"outer_angle": 60.0},
                      {"cap": 2900}, {"cap": 7100}, {"up": 10}, {"up": 130}, {"cap": 5000.0}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                settings({**DEFAULTS, **patch})

    def test_curves_from_older_versions_become_the_custom_mode(self):
        old = {"low": 60, "high": 72, "min_speed": 35, "max_speed": 85, "spike": 5, "outer_angle": 70}
        self.assertEqual(saved_settings(old), {**DEFAULTS, **old, "mode": "custom"})
        four = {k: old[k] for k in ("low", "high", "min_speed", "max_speed")}
        self.assertEqual(saved_settings(four), {**DEFAULTS, **four, "mode": "custom"})
        # Limits above today's maximum come down to it, keeping the gap.
        high = saved_settings({**old, "low": 78, "high": 85})
        self.assertEqual((high["low"], high["high"], high["max_speed"]), (70, 75, 85))

    def test_temperatures_from_before_0_5_apply_to_every_mode(self):
        old = {"mode": "loud", "low": 60, "high": 72, "min_speed": 40, "max_speed": 80, "spike": 5, "outer_angle": 70}
        book = saved_book(old)
        self.assertEqual(book["mode"], "loud")
        self.assertEqual(mode_settings(book), {**defaults("loud"), "low": 60, "high": 72})
        self.assertEqual(mode_settings(book, "silent"), {**defaults("silent"), "low": 60, "high": 72})
        self.assertEqual(mode_settings(book, "custom"), {**defaults("custom"), **old, "mode": "custom"})
        self.assertEqual(saved_book(book), book)
        self.assertEqual(saved_book({**DEFAULTS})["modes"], {})

    def test_damaged_books_take_the_defaults(self):
        clean = {"mode": "normal", "modes": {}}
        for bad in (None, [], {"mode": "turbo", "modes": {}}, {"mode": ["x"], "modes": {"loud": 3, "x": {}}},
                    {"mode": "normal", "modes": {"loud": {"low": "a", "cap": 99}}}):
            with self.subTest(bad=bad):
                self.assertEqual(saved_book(bad), clean)
        kept = saved_book({"mode": "loud", "modes": {"loud": {"low": 60, "high": 70, "cap": 99999}}})
        self.assertEqual(mode_settings(kept), {**defaults("loud"), "low": 60, "high": 70})

    def test_other_formats(self):
        self.assertEqual(saved_settings({"low": 64, "high": 74}), {**DEFAULTS, "low": 64, "high": 74})
        self.assertEqual(saved_settings({"target": 63, "limit": 70}), DEFAULTS)
        self.assertEqual(saved_settings("broken"), DEFAULTS)
        self.assertEqual(saved_settings({**DEFAULTS, "mode": "turbo"})["mode"], DEFAULTS["mode"])


class AdaptiveTests(unittest.TestCase):
    def test_cap_opens_gradually_from_the_limit_to_the_ceiling(self):
        for config in ADAPTIVE.values():
            for high in (60, 70, 75):
                config = {**config, "high": high}
                values = [cap(high + i * (CEILING - high) / 20, config) for i in range(21)]
                self.assertEqual(cap(high - 5, config), MODES[config["mode"]]["cap"])
                self.assertEqual(values[0], MODES[config["mode"]]["cap"])
                self.assertAlmostEqual(values[-1], MAX_RPM)
                self.assertTrue(all(0 < b - a < 420 for a, b in zip(values, values[1:])))

    def test_holds_the_temperature_inside_the_range(self):
        for name, config in ADAPTIVE.items():
            temps, speeds, _ = play(config, watts=17)
            with self.subTest(mode=name):
                self.assertLess(max(temps[-300:]), config["high"])
                self.assertLess(max(speeds[-300:]) - min(speeds[-300:]), 300)   # steady, not pulsing
                self.assertLessEqual(max(speeds[-300:]), MODES[name]["cap"] + 1)

    def test_modes_trade_noise_for_temperature(self):
        quiet, normal, loud = (play(ADAPTIVE[m], watts=20) for m in ("silent", "normal", "loud"))
        self.assertLess(quiet[1][-1], normal[1][-1])
        self.assertLess(normal[1][-1], loud[1][-1])
        self.assertGreater(quiet[0][-1], normal[0][-1])
        self.assertGreater(normal[0][-1], loud[0][-1])

    def test_adapts_to_each_game(self):
        light, heavy = (play(ADAPTIVE["normal"], watts=w)[2] for w in (17, 21))
        self.assertGreater(heavy.hold, light.hold + 300)

    def test_remembered_speed_avoids_the_first_overshoot(self):
        config = ADAPTIVE["normal"]
        temps, _, ctl = play(config, watts=22)
        again, _, _ = play(config, watts=22, hint=round(ctl.hold))
        over = [sum(max(0, t - aim(config) - 1) for t in run[:300]) for run in (temps, again)]
        self.assertGreater(over[0], 20)
        self.assertLess(over[1], over[0] / 2)

    def test_no_sudden_change_anywhere(self):
        """The fan never lurches on its own, whatever the temperature does."""
        for name, config in {**ADAPTIVE, "custom": CUSTOM}.items():
            ctl, last, rnd = FanCurve(), None, random.Random(1)
            for t in range(1200):
                temp = min(88.0, 62 + (t // 60 * 7) % 25 + rnd.gauss(0, 1))
                rpm = ctl.update(temp, temp, last or 2400, config, t)
                if last:
                    self.assertLessEqual(abs(rpm - last), 91, name)
                last = rpm or last

    def test_heavy_load_reaches_full_speed_at_the_ceiling(self):
        for config in (*ADAPTIVE.values(), CUSTOM):
            temps, speeds, ctl = play(config, watts=40)
            self.assertGreater(temps[-1], CEILING)
            self.assertTrue(ctl.full)
            self.assertEqual(round(speeds[-1]), MAX_RPM)

    def test_full_speed_needs_a_sustained_temperature_or_a_critical_one(self):
        config = ADAPTIVE["normal"]
        ctl = FanCurve()
        hold(ctl, 70, config, 0, 60)
        before = ctl.rpm
        hold(ctl, 84, config, 60, 5)                  # a five second spike
        self.assertFalse(ctl.full)
        self.assertLess(ctl.rpm, before + 100)
        hold(ctl, 84, config, 65, 30)
        self.assertTrue(ctl.full)
        self.assertLessEqual(ctl.rpm - before, 40 * FULL_UP)
        hold(ctl, 70, config, 95, 40)
        self.assertFalse(ctl.full)
        ctl = FanCurve()
        hold(ctl, 70, config, 0, 60)
        before = ctl.rpm
        ctl.update(92, 70, 2400, config, 60)
        self.assertFalse(ctl.full)
        ctl.update(92, 70, 2400, config, 61)
        self.assertTrue(ctl.full)
        self.assertGreater(ctl.rpm, before + 700)     # two critical readings do not wait

    def test_stays_a_little_above_valve(self):
        ctl = FanCurve()
        for t in range(120):
            rpm = ctl.update(62, 60, 3000, ADAPTIVE["normal"], t, 3000)
        self.assertAlmostEqual(rpm, 3200, delta=130)

    def test_below_the_start_valve_decides_with_hysteresis(self):
        ctl = FanCurve()
        config = ADAPTIVE["normal"]
        self.assertEqual(ctl.update(45, 48, 0, config, 0), 0)
        self.assertGreaterEqual(hold(ctl, 60, config, 1, 40), MIN_RPM)
        self.assertGreaterEqual(hold(ctl, 53.5, config, 41, 40), MIN_RPM)   # no on/off pulsing
        self.assertEqual(hold(ctl, 48, config, 81, 40), 0)

    def test_slows_down_before_leaving_the_fan_to_valve(self):
        for config in (*ADAPTIVE.values(), CUSTOM):
            ctl = FanCurve()
            last = hold(ctl, 78, config, 0, 60, rpm=4500)
            self.assertGreater(last, 4000)
            for t in range(60, 260):
                rpm = ctl.update(45, 45, 2400, config, t)
                if not rpm:
                    break
                self.assertLessEqual(last - rpm, LANDING + 1)
                last = rpm
            self.assertEqual(rpm, 0)
            self.assertLess(last, MIN_RPM + LANDING + 1)
        # Valve asking for as much or more takes over at once.
        ctl = FanCurve()
        hold(ctl, 74, CUSTOM, 0, 60)
        ctl.engaged = False
        self.assertEqual(ctl._land(ctl.rpm, 1), 0)

    def test_a_brief_lighter_scene_hardly_slows_the_fan(self):
        for name, config in ADAPTIVE.items():
            ctl = FanCurve()
            before = hold(ctl, aim(config) + 1, config, 0, 400, rpm=4400)
            brief = hold(ctl, config["low"] + 2, config, 400, 45)
            self.assertLess(before - brief, 45 * EASE_DOWN + 1, name)
            self.assertLess(hold(ctl, config["low"] + 2, config, 445, 600), brief - 500, name)   # it does if it lasts

    def test_the_user_sets_the_cap_and_how_fast_it_speeds_up(self):
        ctl, config = FanCurve(), {**defaults("loud"), "cap": 4200, "up": 20}
        first = hold(ctl, 74, config, 0, 1, rpm=3000)
        self.assertLessEqual(hold(ctl, 74, config, 1, 10) - first, 10 * 20 + 1)
        self.assertLessEqual(hold(ctl, 74, config, 11, 400), 4201)
        self.assertGreater(hold(FanCurve(), 81, config, 0, 200), MAX_RPM - 1)   # CEILING still opens it fully

    def test_beta_is_loud_with_a_lower_cap(self):
        self.assertEqual({**MODES["beta"], "cap": MODES["loud"]["cap"]}, MODES["loud"])
        self.assertLess(MODES["beta"]["cap"], MODES["loud"]["cap"])

    def test_invalid_telemetry_and_gaps(self):
        for bad in (None, -1, float("nan"), 115):
            with self.assertRaises(ValueError):
                FanCurve().update(bad, 63, 3000, DEFAULTS, 0)
        ctl = FanCurve()
        ctl.update(63, 63, 3000, DEFAULTS, 1)
        with self.assertRaises(ValueError):
            ctl.update(63, 63, 3000, DEFAULTS, 12)


class CustomCurveTests(unittest.TestCase):
    def test_curve_points(self):
        self.assertEqual(curve_rpm(60, CUSTOM), MIN_RPM)        # 30 % = 2190, raised to the floor
        self.assertAlmostEqual(curve_rpm(67.5, CUSTOM), 0.5 * MAX_RPM)
        self.assertAlmostEqual(curve_rpm(75, CUSTOM), 0.7 * MAX_RPM)
        self.assertAlmostEqual(curve_rpm(77.5, CUSTOM), 0.85 * MAX_RPM)
        self.assertEqual(curve_rpm(CEILING, CUSTOM), MAX_RPM)
        self.assertEqual(curve_rpm(90, CUSTOM), MAX_RPM)

    def test_steeper_below_the_start(self):
        config = {**CUSTOM, "min_speed": 50}
        self.assertAlmostEqual(curve_percent(59, config), 50 - outer_slope(config))
        self.assertAlmostEqual(curve_percent(curve_start(config), config), FLOOR)
        self.assertGreater(curve_start({**config, "outer_angle": 80}), curve_start(config))
        self.assertEqual(curve_start(CUSTOM), CUSTOM["low"])   # 30 % is already the floor

    def test_settles_on_the_curve(self):
        temps, speeds, _ = play(CUSTOM, watts=19)
        self.assertLess(max(temps[-300:]) - min(temps[-300:]), 1.0)
        self.assertAlmostEqual(speeds[-1], curve_rpm(temps[-1], CUSTOM), delta=150)

    def test_brief_spike_is_ignored(self):
        def rise(config, seconds):
            ctl = FanCurve()
            base = hold(ctl, 64, config, 0, 60)
            values = [ctl.update(74 if t < seconds else 64, 52, 2400, config, 60 + t) for t in range(40)]
            return max(values) - base
        self.assertLess(rise(CUSTOM, CUSTOM["spike"] - 1), 60)
        self.assertGreater(rise({**CUSTOM, "spike": 0}, 7), 200)
        self.assertGreater(rise(CUSTOM, 30), 300)

    def test_follows_the_hottest_chip_progressively(self):
        ctl = FanCurve()
        config = {**CUSTOM, "spike": 0}
        values = [ctl.update(64, 72, 2400, config, t) for t in range(90)]
        self.assertAlmostEqual(values[-1], curve_rpm(72, config), delta=130)
        self.assertTrue(all(b - a <= CUSTOM_UP + 1 for a, b in zip(values, values[1:])))


class LeaseTests(unittest.TestCase):
    def test_lease_rejects_stale_future_and_previous_sessions(self):
        lease = {"session": "a", "time": 10}
        self.assertTrue(valid_lease(lease, "a", 15))
        for key, now in [("b", 15), ("a", 9), ("a", 18), (None, 15)]:
            self.assertFalse(valid_lease(lease, key, now))
