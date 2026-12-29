"""Running game detection, per-game fan settings and the speed each game needed."""
import json
from pathlib import Path

from .control import MAX_RPM, MIN_RPM, atomic_json, saved_book


def _start_time(entry):
    try:
        stat = (entry / "stat").read_text()
        return int(stat[stat.rindex(")") + 2:].split()[19])
    except (OSError, ValueError, IndexError):
        return 0


def running_app(proc=Path("/proc")):
    """Steam app id of the most recently launched game, or 0.

    Steam starts every game as `reaper SteamLaunch AppId=<id> -- ...`.
    """
    best = (0, 0)
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            args = (entry / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if not args or not args[0].endswith(b"reaper") or b"SteamLaunch" not in args:
            continue
        for arg in args:
            value = arg[6:] if arg.startswith(b"AppId=") else b""
            if value.isdigit() and int(value) > 0:
                started = _start_time(entry)
                if started >= best[0]:
                    best = (started, int(value))
                break
    return best[1]


def _load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: value for key, value in data.items()
            if key.isdigit() and int(key) > 0 and isinstance(value, dict)}


def load_profiles(path):
    return {key: saved_book(value) for key, value in _load(path).items()
            if isinstance(value.get("modes"), dict)
            or (type(value.get("low")) is int and type(value.get("high")) is int)}


def save_profiles(path, profiles):
    atomic_json(path, profiles)


class Memory:
    """Speed that held each game at its temperature, so the next time it starts from there."""
    KEEP = 200       # games
    NEAR = 2         # °C: a speed learned for another target temperature does not apply
    WORTH = 100      # RPM: smaller changes are not written to disk

    def __init__(self, path):
        self.path = Path(path)
        self.games = {key: value for key, value in _load(path).items()
                      if type(value.get("rpm")) is int and MIN_RPM <= value["rpm"] <= MAX_RPM
                      and type(value.get("aim")) in (int, float)}

    def get(self, app, aim):
        known = self.games.get(str(app))
        return known["rpm"] if known and aim is not None and abs(known["aim"] - aim) <= self.NEAR else None

    def learn(self, app, aim, rpm):
        if not app or aim is None or type(rpm) is not int or not MIN_RPM <= rpm <= MAX_RPM:
            return
        known = self.get(app, aim)
        if known is not None and abs(known - rpm) < self.WORTH:
            return
        games = {key: value for key, value in self.games.items() if key != str(app)}
        games[str(app)] = {"rpm": rpm, "aim": round(aim, 1)}  # most recent last
        self.games = dict(list(games.items())[-self.KEEP:])
        atomic_json(self.path, self.games)
