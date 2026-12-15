"""Running game detection and per-game fan curves."""
import json
from pathlib import Path

from .control import DEFAULTS, atomic_json, settings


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


def load_profiles(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}
    profiles = {}
    if isinstance(data, dict):
        for key, value in data.items():
            try:
                if key.isdigit() and int(key) > 0 and isinstance(value, dict):
                    # Profiles from older versions lack newer keys: those take the defaults.
                    profiles[key] = settings({**DEFAULTS, **value})
            except ValueError:
                continue
    return profiles


def save_profiles(path, profiles):
    atomic_json(path, profiles)
