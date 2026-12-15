import json
import math
import os
import tempfile
from pathlib import Path

# Temperature range the user wants. The fan aims at the middle of it.
DEFAULTS = {"low": 60, "high": 72}
LOW_RANGE = (45, 80)
HIGH_MAX = 85
MIN_GAP = 4
MIN_RPM = 2200
MAX_RPM = 7300
HOLD = 1.0          # °C around the middle where the demand is kept as is


def settings(data):
    if not isinstance(data, dict) or set(data) != set(DEFAULTS):
        raise ValueError("Se requieren temperatura mínima y máxima")
    low, high = data["low"], data["high"]
    if type(low) is not int or type(high) is not int:
        raise ValueError("Usa grados enteros")
    if not (LOW_RANGE[0] <= low <= LOW_RANGE[1] and low + MIN_GAP <= high <= HIGH_MAX):
        raise ValueError(f"Mínima de {LOW_RANGE[0]}–{LOW_RANGE[1]} °C y máxima al menos "
                         f"{MIN_GAP} °C superior, hasta {HIGH_MAX} °C")
    return {"low": low, "high": high}


def middle(config):
    return (config["low"] + config["high"]) / 2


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


class AdaptiveFloor:
    """RPM demand in addition to Valve's request. Temperatures in °C, time in seconds.

    - At or above the maximum: speed up fast.
    - Above the middle of the range: speed up in proportion to the excess.
    - Below the middle and not warming: slow down gently, so the fan settles at the
      lowest speed that still holds the middle. Faster when below the minimum.
    """
    def __init__(self):
        self.last = None
        self.smooth = None
        self.trend = 0.0
        self.rpm = MIN_RPM

    def update(self, cpu, gpu, actual_rpm, config, now):
        if any(type(v) not in (int, float) or not math.isfinite(v) or not 0 < v < 115
               for v in (cpu, gpu)):
            raise ValueError("Sensor térmico no disponible")
        if type(actual_rpm) is not int or not 0 <= actual_rpm <= 8500:
            raise ValueError("Tacómetro no disponible")
        hot = max(cpu, gpu)
        if self.last is None:
            self.smooth = hot
            self.rpm = max(MIN_RPM, min(MAX_RPM, actual_rpm))
            dt = 1.0
        else:
            dt = now - self.last
            if not 0 < dt <= 8:
                raise ValueError("Muestreo interrumpido")
        self.last = now
        old = self.smooth
        self.smooth += (hot - old) * -math.expm1(-dt / 3)
        self.trend += ((self.smooth - old) / dt - self.trend) * -math.expm1(-dt / 4)
        predicted = max(hot, self.smooth + min(5, max(0, self.trend * 4)))
        error = predicted - middle(config)
        change = 0
        if predicted >= config["high"]:
            change = 900
        elif error > HOLD:
            change = min(650, 65 * error + 40 * max(0, self.trend))
        elif error < -HOLD and self.trend <= 0.05:
            if predicted < config["low"]:
                change = -min(180, 28 * -error)
            else:
                change = -min(60, 8 + 12 * -error)
        self.rpm = max(MIN_RPM, min(MAX_RPM, self.rpm + change * dt))
        return round(self.rpm)
