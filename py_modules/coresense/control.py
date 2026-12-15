import json
import math
import os
import tempfile
from collections import deque
from pathlib import Path

# Temperature range (°C) and the fan speed (% of MAX_RPM) wanted at each end of it,
# the reading that drives the curve, and how long a rise must last to count (s).
DEFAULTS = {"low": 60, "high": 75, "min_speed": 30, "max_speed": 80, "sensor": "max", "spike": 8}
SENSORS = ("max", "cpu", "gpu", "avg")
SPIKE_MAX = 20
LOW_RANGE = (45, 80)
HIGH_MAX = 85
MIN_GAP = 4
MIN_RPM = 2200
MAX_RPM = 7300
RELEASE = 3          # °C below the minimum where Valve decides alone again
OVERSHOOT = 5        # °C above the maximum to reach 100 %
UP_RATE = 500        # RPM per second
UP_RATE_HOT = 1200   # RPM per second at or above the maximum
DOWN_RATE = 150      # RPM per second
DOWN_DEADBAND = 100  # RPM: ignore smaller reductions so the fan does not pulse


def settings(data):
    if not isinstance(data, dict) or set(data) != set(DEFAULTS):
        raise ValueError("Se requieren temperaturas y velocidades")
    if data["sensor"] not in SENSORS:
        raise ValueError("Sensor desconocido")
    if any(type(v) is not int for k, v in data.items() if k != "sensor"):
        raise ValueError("Usa números enteros")
    if not 0 <= data["spike"] <= SPIKE_MAX:
        raise ValueError(f"Filtro de picos de 0–{SPIKE_MAX} s")
    low, high, slow, fast = data["low"], data["high"], data["min_speed"], data["max_speed"]
    if not (LOW_RANGE[0] <= low <= LOW_RANGE[1] and low + MIN_GAP <= high <= HIGH_MAX):
        raise ValueError(f"Mínima de {LOW_RANGE[0]}–{LOW_RANGE[1]} °C y máxima al menos "
                         f"{MIN_GAP} °C superior, hasta {HIGH_MAX} °C")
    if not (30 <= slow <= 90 and slow <= fast <= 100):
        raise ValueError("Velocidad mínima de 30–90 % y máxima igual o superior, hasta 100 %")
    return dict(data)


def saved_settings(data):
    """Read stored settings; older formats keep what is still valid and take defaults for the rest."""
    try:
        return settings(data)
    except ValueError:
        pass
    if isinstance(data, dict):
        known = {k: v for k, v in data.items() if k in DEFAULTS}
        for keep in (known, {k: known[k] for k in ("low", "high") if k in known}):
            try:
                return settings({**DEFAULTS, **keep})
            except ValueError:
                pass
    return DEFAULTS.copy()


def reading(cpu, gpu, sensor):
    """Temperature that drives the curve."""
    return {"max": max(cpu, gpu), "cpu": cpu, "gpu": gpu, "avg": (cpu + gpu) / 2}[sensor]


def curve_rpm(temp, config):
    """Fan speed the user asked for at this temperature (only meaningful from the minimum up)."""
    low, high = config["low"], config["high"]
    if temp <= high:
        share = max(0.0, (temp - low) / (high - low))
        percent = config["min_speed"] + (config["max_speed"] - config["min_speed"]) * share
    else:
        share = min(1.0, (temp - high) / OVERSHOOT)
        percent = config["max_speed"] + (100 - config["max_speed"]) * share
    return max(MIN_RPM, min(MAX_RPM, percent / 100 * MAX_RPM))


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf8",
                                     delete=False) as file:
        tmp = Path(file.name)
        try:
            json.dump(data, file, allow_nan=False)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class FanCurve:
    """Minimum RPM demand added to Valve's request, from the user's temperature curve.

    Returns 0 below the range: Valve's own curve decides, so the fan can stop at idle.
    From the minimum temperature the speed follows a straight line from min_speed to
    max_speed at the maximum temperature, then climbs to 100 % within OVERSHOOT degrees.
    Changes are rate limited (faster up than down) on a smoothed temperature.

    Brief spikes (an app or game loading) are ignored: a rise only counts once it has
    lasted `spike` seconds (the lowest reading of that window is used). Readings at or
    past the 100 % point always count at once. Valve's own curve keeps running below.
    """
    def __init__(self):
        self.last = None
        self.smooth = None
        self.engaged = False
        self.rpm = 0.0
        self.window = deque()

    def filtered(self, value, config, now):
        self.window.append((now, value))
        while self.window and self.window[0][0] < now - config["spike"]:
            self.window.popleft()
        if value >= config["high"] + OVERSHOOT:
            return value
        return min(v for _, v in self.window)

    def update(self, cpu, gpu, actual_rpm, config, now):
        if any(type(v) not in (int, float) or not math.isfinite(v) or not 0 < v < 115
               for v in (cpu, gpu)):
            raise ValueError("Sensor térmico no disponible")
        if type(actual_rpm) is not int or not 0 <= actual_rpm <= 8500:
            raise ValueError("Tacómetro no disponible")
        if self.last is not None and not 0 < now - self.last <= 8:
            raise ValueError("Muestreo interrumpido")
        hot = self.filtered(reading(cpu, gpu, config["sensor"]), config, now)
        if self.last is None:
            self.smooth = hot
            dt = 1.0
        else:
            dt = now - self.last
            # Follow rises sooner than drops; both smoothed so one-second spikes do not move the fan.
            tau = 2 if hot > self.smooth else 4
            self.smooth += (hot - self.smooth) * -math.expm1(-dt / tau)
        self.last = now
        if self.smooth >= config["low"]:
            self.engaged = True
        elif self.smooth < config["low"] - RELEASE:
            self.engaged = False
        if not self.engaged:
            self.rpm = 0.0
            return 0
        target = curve_rpm(self.smooth, config)
        if self.rpm < MIN_RPM:
            # Start from what the fan already does, never below the curve's floor.
            self.rpm = max(MIN_RPM, min(MAX_RPM, actual_rpm))
        if target > self.rpm:
            rate = UP_RATE_HOT if self.smooth >= config["high"] else UP_RATE
            self.rpm = min(target, self.rpm + rate * dt)
        elif target < self.rpm - DOWN_DEADBAND:
            self.rpm = max(target, self.rpm - DOWN_RATE * dt)
        return round(self.rpm)
