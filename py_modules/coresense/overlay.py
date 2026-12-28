"""On-screen overlay through Steam's own mangoapp (Gaming Mode only).

gamescope starts mangoapp with MANGOHUD_CONFIGFILE pointing at a file that Steam
rewrites when the Performance Overlay level changes. mangoapp reloads that file
when it is modified, so the file is always written in place (same inode).
"""
import time
from pathlib import Path

MARK = "# CoreSense overlay"
# Lines Steam writes for gamescope itself (FSR/NIS sharpness, control socket).
STEAM_KEYS = ("control", "mangoapp_steam", "fsr_steam_sharpness", "nis_steam_sharpness")
DEFAULT_PREFIX = ["control=mangohud", "mangoapp_steam", "fsr_steam_sharpness=5", "nis_steam_sharpness=10"]
# Plugin item -> MangoHud key, in the order shown on screen.
KEYS = {
    "fps": "fps", "fps_low_1": None, "fps_low_01": None, "fps_graph": "frame_timing",
    "cpu_load": "cpu_stats", "cpu_temp": "cpu_temp", "cpu_power": "cpu_power", "cpu_clock": "cpu_mhz",
    "gpu_load": "gpu_stats", "gpu_temp": "gpu_temp", "gpu_power": "gpu_power", "gpu_clock": "gpu_core_clock",
    "ram": "ram", "vram": "vram",
    "battery": "battery", "battery_time": "battery_time", "battery_power": "battery_watt",
    "tdp": None, "fan": "fan", "throttling": "throttling_status",
}
# Low FPS share one MangoHud row: fps_metrics with the fractions to show.
FPS_LOWS = {"fps_low_1": "0.01", "fps_low_01": "0.001"}
# MangoHud draws these inside another row, which must then be shown too.
NEEDS = {
    "cpu_stats": ("cpu_temp", "cpu_power", "cpu_mhz"),
    "gpu_stats": ("gpu_temp", "gpu_power", "gpu_core_clock", "vram"),
    "battery": ("battery_time", "battery_watt"),
}
LOCATE_EVERY = 10


def steam_prefix(text):
    lines = [line.strip() for line in (text or "").splitlines()]
    prefix = [line for line in lines if line.split("=", 1)[0] in STEAM_KEYS]
    return prefix or list(DEFAULT_PREFIX)


def build(overlay, prefix, tdp):
    """Return the mangoapp config for the plugin's overlay preferences."""
    items = overlay["items"]
    wanted = {KEYS[name] for name, on in items.items() if on and KEYS[name]}
    for parent, children in NEEDS.items():
        if wanted & set(children):
            wanted.add(parent)
    lines = [MARK, *prefix, "legacy_layout=0", "horizontal", "hud_no_margin", "table_columns=20",
             f"position={overlay['position']}", f"font_size={overlay['font_size']}", "frametime=0"]
    for name in KEYS:
        key = KEYS[name]
        if key is None:
            if name == "fps_low_1":
                lows = [value for item, value in FPS_LOWS.items() if items.get(item)]
                if lows:
                    lines.append("fps_metrics=" + ",".join(lows))
            elif name == "tdp" and items.get("tdp") and tdp:
                lines.append(f"custom_text=TDP {tdp} W")
        elif key in wanted:
            lines.append(key)
    # MangoHud enables some rows by default: turn the rest off explicitly.
    lines += [f"{key}=0" for key in KEYS.values() if key and key not in wanted]
    return "\n".join(lines) + "\n"


def write_in_place(path, text):
    with open(path, "r+", encoding="utf8") as file:
        file.seek(0)
        file.write(text)
        file.truncate()


class Overlay:
    def __init__(self, backup, proc=Path("/proc"), clock=time.monotonic):
        self.proc = proc
        self.backup = Path(backup)
        self.clock = clock
        self.path = None
        self.checked = None
        self.steam = self._read(self.backup)
        self.active = False
        self.idle = False    # overlay off and Steam's level already given back

    @staticmethod
    def _read(path):
        try:
            return Path(path).read_text(encoding="utf8")
        except (OSError, UnicodeError):
            return None

    def locate(self):
        """Find the config file of the running mangoapp, if any."""
        now = self.clock()
        if self.checked is not None and now - self.checked < LOCATE_EVERY:
            if self.path is None or self.path.is_file():
                return self.path
        self.checked = now
        self.path = None
        for entry in self.proc.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                if (entry / "comm").read_text().strip() != "mangoapp":
                    continue
                env = (entry / "environ").read_bytes().split(b"\0")
            except OSError:
                continue
            for item in env:
                if item.startswith(b"MANGOHUD_CONFIGFILE="):
                    path = Path(item.split(b"=", 1)[1].decode(errors="replace"))
                    if path.is_file():
                        self.path = path
                        return path
        return None

    def _remember(self, text):
        if text is not None and not text.startswith(MARK) and text != self.steam:
            self.steam = text
            try:
                self.backup.parent.mkdir(parents=True, exist_ok=True)
                self.backup.write_text(text, encoding="utf8")
            except OSError:
                pass

    def sync(self, overlay, tdp):
        """Apply or remove the plugin overlay. Returns whether mangoapp was found."""
        if overlay["enabled"]:
            if self.idle:
                self.checked = None  # just turned on: look for mangoapp now
            self.idle = False
        elif self.idle:
            return self.path is not None
        path = self.locate()
        if path is None:
            self.active = False
            return False
        current = self._read(path)
        if current is None:
            self.path = None
            return False
        self._remember(current)
        if overlay["enabled"]:
            desired = build(overlay, steam_prefix(self.steam), tdp)
            if current != desired:
                write_in_place(path, desired)
            self.active = True
        else:
            self.restore()
            self.idle = True
        return True

    def restore(self):
        """Give the file back to Steam's last written level."""
        self.active = False
        path = self.path
        current = self._read(path) if path else None
        if current is None or not current.startswith(MARK):
            return
        steam = self.steam or "\n".join([*DEFAULT_PREFIX, "no_display"]) + "\n"
        write_in_place(path, steam)
