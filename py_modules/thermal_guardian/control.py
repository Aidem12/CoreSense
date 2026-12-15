import json
import math
import os
import tempfile
from pathlib import Path

DEFAULTS = {"target": 63, "limit": 70}
MIN_RPM = 2200
MAX_RPM = 7300


def settings(data):
    if not isinstance(data, dict) or set(data) != set(DEFAULTS):
        raise ValueError("Se requieren objetivo y límite")
    target, limit = data["target"], data["limit"]
    if type(target) is not int or type(limit) is not int:
        raise ValueError("Usa grados enteros")
    if not (50 <= target <= 80 and target + 3 <= limit <= 85):
        raise ValueError("Objetivo de 50–80 °C y límite al menos 3 °C superior, hasta 85 °C")
    return {"target": target, "limit": limit}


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
    """RPM demand in addition to Valve's request. Temperatures in °C, time in seconds."""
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
        error = predicted - config["target"]
        # Hold in the target band. Integral action retains the RPM needed at steady load.
        change = 0
        if predicted >= config["limit"]:
            change = 900
        elif error > 2:
            change = min(650, 65 * error + 40 * max(0, self.trend))
        elif error < -3:
            change = -min(180, 28 * -error)
        self.rpm = max(MIN_RPM, min(MAX_RPM, self.rpm + change * dt))
        return round(self.rpm)
