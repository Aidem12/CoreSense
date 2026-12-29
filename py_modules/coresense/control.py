import json
import math
import os
import statistics
import tempfile
from collections import deque
from pathlib import Path

MIN_RPM = 2200
MAX_RPM = 7300
FLOOR = MIN_RPM * 100 / MAX_RPM  # % below which Valve decides (the fan may stop)
CEILING = 80         # °C: every mode reaches full speed here
CRITICAL = 90        # °C: two readings in a row ask for full speed without waiting

# Adaptive modes. The user can change the temperatures, `cap` and `up` of each; the mode decides the rest.
#   aim: where between start and limit the temperature is held (0–1)
#   cap: RPM not exceeded up to the limit. From there it opens gradually to MAX_RPM at CEILING
#   up, down: RPM per second (while the game is running and below the cap, EASE_DOWN)
#   margin: RPM kept above Valve's own demand, so its changes are not heard
#   boost: how much faster it learns the needed speed while above the limit
MODES = {
    "silent": {"aim": 0.90, "cap": 4500, "up": 30, "down": 25, "margin": 0, "boost": 2},
    "normal": {"aim": 0.65, "cap": 5300, "up": 50, "down": 30, "margin": 200, "boost": 3},
    "loud": {"aim": 0.35, "cap": 6300, "up": 90, "down": 40, "margin": 300, "boost": 3},
    # "Fuerte" on the panel: "loud" with a lower cap, below 6000 RPM.
    "beta": {"aim": 0.35, "cap": 5800, "up": 90, "down": 40, "margin": 300, "boost": 3},
}
CUSTOM = "custom"    # the user's own curve: the four last settings below

# Temperatures in °C. Only for the custom curve: fan speed (% of MAX_RPM) at each of them,
# how long a spike may last without being heard (s) and the angle of the curve below the
# start (degrees, as drawn on the panel chart). Everything follows the hottest of CPU and GPU.
# cap and up: only for the adaptive modes, the user's own version of the ones in MODES.
DEFAULTS = {"mode": "normal", "low": 55, "high": 75,
            "min_speed": 30, "max_speed": 70, "spike": 8, "outer_angle": 60,
            "cap": MODES["normal"]["cap"], "up": MODES["normal"]["up"]}
CAP_RANGE = (3000, 7000)   # RPM
UP_RANGE = (20, 120)       # RPM per second
SPIKE_MAX = 20
ANGLE_RANGE = (45, 85)
CHART_RATIO = 4      # the panel chart draws 1 °C as wide as 4 % is tall
LOW_RANGE = (45, 70)
HIGH_MAX = 75        # leaves 5 °C to contain the temperature before CEILING
MIN_GAP = 5
RELEASE = 3          # °C below the start where Valve decides alone again

WINDOW = 15          # s: median of the readings, so brief spikes are not heard
SMOOTH = 4           # s
DEADBAND = 1.0       # °C around the aim where the learned speed does not change
KP = 60              # RPM per °C
KI = 1.2             # RPM per °C and second
APPROACH = 120       # s: how long a lighter scene must last before the fan really slows down
EASE_DOWN = 8        # RPM per second
LANDING = 60         # RPM per second on the way back to Valve, instead of stopping at once
OUT_DEADBAND = 120   # RPM: smaller corrections are not worth hearing
CUSTOM_UP = 60      # RPM per second
CUSTOM_DOWN = 40
FULL_UP = 80        # RPM per second once CEILING is reached
CRITICAL_UP = 800
FULL_RELEASE = 4     # °C below CEILING where full speed ends


def defaults(mode):
    """The plugin's own values for a mode."""
    own = MODES.get(mode, MODES["normal"])
    return {**DEFAULTS, "mode": mode, "cap": own["cap"], "up": own["up"]}


def settings(data):
    if not isinstance(data, dict) or set(data) != set(DEFAULTS):
        raise ValueError("Se requieren perfil, temperaturas y velocidades")
    if data["mode"] != CUSTOM and data["mode"] not in MODES:
        raise ValueError("Perfil de ventilación desconocido")
    if any(type(v) is not int for k, v in data.items() if k != "mode"):
        raise ValueError("Usa números enteros")
    if not 0 <= data["spike"] <= SPIKE_MAX:
        raise ValueError(f"Filtro de picos de 0–{SPIKE_MAX} s")
    low, high, slow, fast = data["low"], data["high"], data["min_speed"], data["max_speed"]
    if not (LOW_RANGE[0] <= low <= LOW_RANGE[1] and low + MIN_GAP <= high <= HIGH_MAX):
        raise ValueError(f"Inicio de {LOW_RANGE[0]}–{LOW_RANGE[1]} °C y límite al menos "
                         f"{MIN_GAP} °C superior, hasta {HIGH_MAX} °C")
    if not (30 <= slow <= 90 and slow <= fast <= 100):
        raise ValueError("Velocidad inicial de 30–90 % y velocidad en el límite igual o superior, hasta 100 %")
    if not ANGLE_RANGE[0] <= data["outer_angle"] <= ANGLE_RANGE[1]:
        raise ValueError(f"Inclinación fuera del rango de {ANGLE_RANGE[0]}–{ANGLE_RANGE[1]}°")
    if not (CAP_RANGE[0] <= data["cap"] <= CAP_RANGE[1] and UP_RANGE[0] <= data["up"] <= UP_RANGE[1]):
        raise ValueError("Giro máximo o rapidez fuera de rango")
    return dict(data)


def saved_settings(data):
    """Read stored settings. A curve from an older version becomes the custom mode, with its
    temperatures brought inside today's range; what is not valid takes the default."""
    try:
        return settings(data)
    except ValueError:
        pass
    if not isinstance(data, dict):
        return DEFAULTS.copy()
    known = {k: v for k, v in data.items() if k in DEFAULTS}
    if "mode" not in known and "min_speed" in known:
        known["mode"] = CUSTOM
    if all(type(known.get(k)) is int for k in ("low", "high")):
        known["high"] = max(LOW_RANGE[0] + MIN_GAP, min(HIGH_MAX, known["high"]))
        known["low"] = max(LOW_RANGE[0], min(LOW_RANGE[1], known["high"] - MIN_GAP, known["low"]))
    for names in (DEFAULTS, ("mode", "low", "high"), ("low", "high")):
        keep = {k: known[k] for k in names if k in known}
        try:
            mode = keep.get("mode")
            return settings({**defaults(mode if mode == CUSTOM or mode in MODES else DEFAULTS["mode"]), **keep})
        except (ValueError, TypeError):
            pass
    return DEFAULTS.copy()


# What is stored: the mode in use and, for each mode the user has changed, its values.
#   {"mode": "loud", "modes": {"loud": {...}}}
def mode_settings(book, mode=None):
    """Settings of a mode, by default the one in use."""
    mode = mode or book["mode"]
    return {**(book["modes"].get(mode) or defaults(mode))}


def with_settings(book, config, use=True):
    """A copy of the book with these settings for their mode; the plugin's own are not stored."""
    modes = {name: values for name, values in book["modes"].items() if name != config["mode"]}
    if config != defaults(config["mode"]):
        modes[config["mode"]] = dict(config)
    return {"mode": config["mode"] if use else book["mode"], "modes": modes}


def saved_book(data):
    """Read a stored book. Until 0.4 there was a single set of temperatures for every mode:
    each one starts with them, so nothing changes after updating."""
    book = {"mode": DEFAULTS["mode"], "modes": {}}
    if not isinstance(data, dict):
        return book
    if isinstance(data.get("modes"), dict):
        for name in (*MODES, CUSTOM):
            if isinstance(data["modes"].get(name), dict):
                book = with_settings(book, saved_settings({**data["modes"][name], "mode": name}), use=False)
        if data.get("mode") in (*MODES, CUSTOM):
            book["mode"] = data["mode"]
        return book
    old = saved_settings(data)
    for name in (*MODES, CUSTOM):
        values = {**defaults(name), "low": old["low"], "high": old["high"]}
        if name == CUSTOM:
            values = {**old, "mode": CUSTOM, "cap": values["cap"], "up": values["up"]}
        book = with_settings(book, values, use=False)
    return {**book, "mode": old["mode"]}


def aim(config):
    """Temperature an adaptive mode tries to hold; None for the custom curve."""
    mode = MODES.get(config["mode"])
    return config["low"] + mode["aim"] * (config["high"] - config["low"]) if mode else None


def cap(temp, config):
    """Highest RPM an adaptive mode asks for: fixed up to the limit, then opening
    gradually, slowly at first when there is room, up to full speed at CEILING."""
    limit = config["cap"]
    if temp <= config["high"]:
        return float(limit)
    room = CEILING - config["high"]
    shape = 1 + min(1.0, (room - 5) / 5) / 2
    return limit + (MAX_RPM - limit) * min(1.0, (temp - config["high"]) / room) ** shape


def outer_slope(config):
    """% per °C of the custom curve below the start."""
    return math.tan(math.radians(config["outer_angle"])) * CHART_RATIO


def curve_start(config):
    """Temperature from which CoreSense asks for a speed."""
    if config["mode"] != CUSTOM:
        return config["low"]
    return config["low"] - max(0.0, config["min_speed"] - FLOOR) / outer_slope(config)


def curve_percent(temp, config):
    """The custom curve in three parts: steep below the start, the user's line up to the
    limit, and from there a straight line to 100 % at CEILING."""
    low, high, slow, fast = config["low"], config["high"], config["min_speed"], config["max_speed"]
    if temp < low:
        return slow - outer_slope(config) * (low - temp)
    if temp <= high:
        return slow + (fast - slow) * (temp - low) / (high - low)
    return min(100.0, fast + (100 - fast) * (temp - high) / (CEILING - high))


def curve_rpm(temp, config):
    """Fan speed of the custom curve (only meaningful from curve_start up)."""
    return max(MIN_RPM, min(MAX_RPM, curve_percent(temp, config) / 100 * MAX_RPM))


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
    """Minimum RPM demand added to Valve's request.

    Returns 0 below the start temperature, once it has slowed down: Valve's own curve
    decides, so the fan can stop.

    The adaptive modes hold a temperature inside the user's range by learning the speed each
    game needs (`hold`) instead of following a fixed curve. The learned speed moves slowly
    and never past the mode's cap, which only opens above the limit.

    Both kinds use the median of the last seconds, so opening an app or loading a level is
    not heard, and both ask for full speed once the temperature stays at CEILING.
    """
    def __init__(self):
        self.last = None
        self.smooth = None
        self.slow = None     # the same temperature over minutes
        self.native = 0.0
        self.engaged = False
        self.full = False
        self.critical = 0
        self.rpm = None      # what CoreSense asks for
        self.hold = None     # learned speed
        self.app = None
        self.window = deque()

    def _filter(self, value, native, config, now, dt):
        span = 2 * config["spike"] if config["mode"] == CUSTOM else WINDOW
        self.window.append((now, value, native))
        while self.window[0][0] <= now - span and len(self.window) > 1:
            self.window.popleft()
        middle = statistics.median(v for _, v, _ in self.window)
        weight = -math.expm1(-dt / SMOOTH)
        if self.smooth is None:
            self.smooth = middle
        self.smooth += (middle - self.smooth) * weight
        if self.slow is None:
            self.slow = middle
        self.slow += (middle - self.slow) * -math.expm1(-dt / APPROACH)
        self.native = statistics.median(n for _, _, n in self.window)

    def _adaptive(self, config, dt):
        mode, temp, target = MODES[config["mode"]], self.smooth, aim(config)
        top = cap(temp, config)
        error = temp - target
        error = 0.0 if abs(error) < DEADBAND else error - math.copysign(DEADBAND, error)
        self.hold = max(MIN_RPM, min(top, self.hold))
        want = self.hold + KP * error
        if not (want >= top and error > 0) and not (want <= MIN_RPM and error < 0):
            self.hold += KI * error * dt * (mode["boost"] if temp > config["high"] else 1)
        # Near the start there is little to cool: open up to the cap on the way to the aim.
        # The slow temperature keeps it open through a brief lighter scene.
        if temp < target:
            way = (max(temp, self.slow) - config["low"]) / (target - config["low"])
            top = MIN_RPM + (top - MIN_RPM) * min(1.0, max(0.0, way))
        want = min(top, want)
        if temp > config["high"] and want < top:
            # The closer to CEILING, the less it waits for the learned speed.
            want += (top - want) * min(1.0, (temp - config["high"]) / (CEILING - config["high"]))
        if mode["margin"] and self.native:
            want = max(want, self.native + mode["margin"])
        easy = temp > config["low"] and self.rpm <= config["cap"]
        return want, config["up"], EASE_DOWN if easy else mode["down"]

    def _land(self, native, dt):
        """Slow down to what Valve asks for before leaving the fan to it."""
        if self.rpm is not None:
            self.rpm -= LANDING * dt
            if self.rpm <= max(MIN_RPM, native):
                self.rpm = None
        return round(self.rpm or 0)

    def update(self, cpu, gpu, actual_rpm, config, now, native=0, app=0, hint=None):
        """native: what Valve asks for now. app, hint: running game and the speed it needed last time."""
        if any(type(v) not in (int, float) or not math.isfinite(v) or not 0 < v < 115
               for v in (cpu, gpu)):
            raise ValueError("Sensor térmico no disponible")
        if type(actual_rpm) is not int or not 0 <= actual_rpm <= 8500:
            raise ValueError("Tacómetro no disponible")
        if self.last is not None and not 0 < now - self.last <= 8:
            raise ValueError("Muestreo interrumpido")
        dt = 1.0 if self.last is None else now - self.last
        self.last = now
        hot = max(cpu, gpu)
        self._filter(hot, native, config, now, dt)
        if app != self.app:
            self.app = app
            if type(hint) is int:
                self.hold = float(hint)
        self.critical = self.critical + 1 if hot >= CRITICAL else 0
        if self.smooth >= CEILING or self.critical >= 2:
            self.full = True
        elif self.smooth < CEILING - FULL_RELEASE and hot < CRITICAL:
            self.full = False
        start = curve_start(config)
        if self.smooth >= start or self.full:
            self.engaged = True
        elif self.smooth < start - RELEASE:
            self.engaged = False
        if not self.engaged:
            return self._land(native, dt)
        if self.rpm is None:
            self.rpm = float(max(MIN_RPM, min(MAX_RPM, actual_rpm)))  # from what the fan already does
        if self.hold is None:
            self.hold = self.rpm
        if config["mode"] == CUSTOM:
            want, up, down = curve_rpm(self.smooth, config), CUSTOM_UP, CUSTOM_DOWN
        else:
            want, up, down = self._adaptive(config, dt)
        if self.full:
            want, up = MAX_RPM, CRITICAL_UP if self.critical >= 2 else FULL_UP
        want = max(MIN_RPM, min(MAX_RPM, want))
        if abs(want - self.rpm) > OUT_DEADBAND or want == MAX_RPM:
            self.rpm += max(-down * dt, min(up * dt, want - self.rpm))
        return round(self.rpm)
