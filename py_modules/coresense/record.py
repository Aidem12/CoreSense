"""Local record of each game: one line per second, for tuning the fan. It never leaves the console."""
import contextlib
import csv
import io
import os
import tempfile
import time
from pathlib import Path

from .control import MODES

FIELDS = ("time", "app", "cpu", "gpu", "rpm", "command", "floor", "hold", "power", "tdp",
          "on", "full", "mode", "low", "high", "note")
FLUSH = 60                # lines kept in memory between writes
FILE_LIMIT = 3_000_000    # bytes; one older file of the same size is kept
MENU_EVERY = 5            # seconds between lines while no game is running
GAP = 600                 # seconds without lines that separate two sessions of a game
SHORTEST = 60             # lines: shorter sessions are not listed
SURGE, SURGE_SECONDS, SURGE_REST = 1000, 10, 30   # RPM gained in that time; counted once per rest


def _line(values):
    text = io.StringIO()
    csv.writer(text, lineterminator="\n").writerow(values)
    return text.getvalue()


class Recorder:
    def __init__(self, path):
        self.path = Path(path)
        self.older = self.path.with_suffix(".old.csv")
        self.pending = []
        self.note = ""
        self.last = 0

    def add(self, now, app, sample, power, tdp, config, status, on, note=""):
        """Queue one line. True when the queue is due to be written."""
        if not app and note == self.note and 0 <= now - self.last < MENU_EVERY:
            return False
        mode = config["mode"]
        if mode == "custom":
            mode += ":{min_speed}-{max_speed}-{spike}-{outer_angle}".format(**config)
        elif any(config[key] != MODES[mode][key] for key in ("cap", "up")):
            mode += ":{cap}-{up}".format(**config)
        self.pending.append(_line((
            round(now), app, sample["cpu"], sample["gpu"], sample["rpm"], status.get("command"),
            status.get("floor"), status.get("hold"), power, tdp, int(on), int(bool(status.get("full"))),
            mode, config["low"], config["high"], note if note != self.note else "")))
        self.note = note
        self.last = now
        return len(self.pending) >= FLUSH

    def flush(self):
        lines, self.pending = self.pending, []
        if not lines:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(FileNotFoundError):
            if self.path.stat().st_size > FILE_LIMIT:
                os.replace(self.path, self.older)
        with self.path.open("a", encoding="utf8", newline="") as file:
            if file.tell() == 0:
                file.write(_line(FIELDS))
            file.writelines(lines)

    def text(self):
        parts = []
        for path in (self.older, self.path):
            with contextlib.suppress(OSError):
                parts.append(path.read_text(encoding="utf8", errors="replace"))
        return parts

    def sessions(self, count=3):
        """Summary of the latest games, newest first."""
        groups = []
        for part in self.text():
            for row in csv.DictReader(io.StringIO(part)):
                try:
                    point = {"time": int(row["time"]), "app": int(row["app"]), "rpm": int(row["rpm"]),
                             "temp": max(float(row["cpu"]), float(row["gpu"])), "on": row["on"] == "1",
                             "mode": row["mode"].split(":")[0], "low": int(row["low"]), "high": int(row["high"])}
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue   # a line cut short by a power loss, or a lost sensor
                last = groups[-1][-1] if groups else None
                if last and last["app"] == point["app"] and 0 <= point["time"] - last["time"] < GAP:
                    groups[-1].append(point)
                else:
                    groups.append([point])
        games = [group for group in groups if group[0]["app"] and len(group) >= SHORTEST]
        return [summary(group) for group in reversed(games[-count:])]

    def export(self, folder, about):
        """Write everything into one file in `folder`, owned by whoever owns the folder."""
        folder = Path(folder)
        owner = folder.stat()
        target = folder / "CoreSense-partidas.csv"
        with tempfile.NamedTemporaryFile(dir=folder, mode="w", encoding="utf8", newline="", delete=False) as file:
            temporary = Path(file.name)
            try:
                file.writelines(f"# {line}\n" for line in about)
                file.writelines(self.text())
                file.flush()
                os.fchmod(file.fileno(), 0o644)
                if os.geteuid() == 0:
                    os.fchown(file.fileno(), owner.st_uid, owner.st_gid)
                os.replace(temporary, target)
            finally:
                temporary.unlink(missing_ok=True)
        return str(target)


def summary(points):
    count = len(points)
    temps = [point["temp"] for point in points]
    surges, rest, start = 0, 0, 0
    for index, point in enumerate(points):
        while point["time"] - points[start]["time"] > SURGE_SECONDS:
            start += 1
        if point["time"] >= rest and point["rpm"] - min(p["rpm"] for p in points[start:index + 1]) >= SURGE:
            surges += 1
            rest = point["time"] + SURGE_REST
    last = points[-1]
    on = sum(point["on"] for point in points) * 2 >= count
    return {"app": last["app"], "end": last["time"], "minutes": round(count / 60),
            "mode": last["mode"] if on else None, "low": last["low"], "high": last["high"],
            "average": round(sum(temps) / count), "peak": round(max(temps)),
            "rpm": round(sum(point["rpm"] for point in points) / count),
            "over": round(sum(p["temp"] > p["high"] for p in points) * 100 / count),
            "ceiling": round(sum(temp >= 80 for temp in temps) * 100 / count),
            "surges": surges}


def about(model, version, learned, journal):
    """Comment lines that open the exported file."""
    return [f"CoreSense {version} · {model} · {time.strftime('%Y-%m-%d %H:%M')}",
            f"learned {learned}", *(f"journal {line}" for line in journal)]


def downloads(home):
    """The user's downloads folder, or their home if there is none."""
    home = Path(home)
    return next((home / name for name in ("Downloads", "Descargas") if (home / name).is_dir()), home)
