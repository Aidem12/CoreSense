import os
import platform
import re
from pathlib import Path


def read(path):
    try:
        return path.read_text(encoding="utf8").strip()
    except (OSError, UnicodeError):
        return ""


def number(path, scale, low, high):
    try:
        value = int(read(path)) / scale
        return value if low <= value <= high else None
    except (ValueError, OverflowError):
        return None


# Oldest BIOS of each board where fan1_target takes RPM and 0 gives the fan back to the EC
# (bios_compatibility_check in Valve's fancontrol.py).
BIOS = {"Jupiter": ("F7A", 106), "Galileo": ("F7G", 7)}


class Hardware:
    def __init__(self, sys=Path("/sys"), os_release=Path("/etc/os-release")):
        dmi = sys / "class/dmi/id"
        self.vendor = read(dmi / "sys_vendor")
        self.board = read(dmi / "board_name")
        self.bios = read(dmi / "bios_version")
        self.model = {"Jupiter": "Steam Deck LCD", "Galileo": "Steam Deck OLED"}.get(
            self.board, "Equipo desconocido") if self.vendor == "Valve" else "Equipo desconocido"
        self.steamos = bool(re.search(r'^ID=["\']?steamos["\']?$', read(os_release), re.M))
        self.hwmon = sys / "class/hwmon"
        self.thermal = sys / "class/thermal"
        self.discover()

    def discover(self):
        groups = {}
        for chip in sorted(self.hwmon.glob("hwmon*")):
            groups.setdefault(read(chip / "name"), []).append(chip.resolve())
        self.groups = groups
        fans = groups.get("steamdeck_hwmon", []) + groups.get("jupiter", [])
        self.fan = fans[0] if len(fans) == 1 else None
        cpu = groups.get("acpitz", []) or groups.get("k10temp", [])
        self.cpu = cpu[0] / "temp1_input" if len(cpu) == 1 else None
        if self.cpu is None:
            zones = [z for z in self.thermal.glob("thermal_zone*") if read(z / "type") == "acpitz"]
            if len(zones) == 1:
                self.cpu = zones[0] / "temp"
        gpus = groups.get("amdgpu", [])
        self.gpu = gpus[0] / "temp1_input" if len(gpus) == 1 else None

    def sample(self):
        rpm = number(self.fan / "fan1_input", 1, 0, 8500) if self.fan else None
        return {"cpu": number(self.cpu, 1000, 1, 114) if self.cpu else None,
                "gpu": number(self.gpu, 1000, 1, 114) if self.gpu else None,
                "rpm": int(rpm) if rpm is not None else None}

    def tdp(self):
        """APU power limit set by SteamOS, in whole watts."""
        gpus = self.groups.get("amdgpu", [])
        value = number(gpus[0] / "power1_cap", 1_000_000, 1, 100) if len(gpus) == 1 else None
        return round(value) if value is not None else None

    def power(self):
        """Watts the APU is drawing."""
        gpus = self.groups.get("amdgpu", [])
        value = number(gpus[0] / "power1_average", 1_000_000, 0, 100) if len(gpus) == 1 else None
        return round(value, 1) if value is not None else None

    def native_inputs_ready(self):
        # These are also needed by the supported Valve profiles (including SSD cooling).
        for name, leaf, scale, low, high in (
            ("acpitz", "temp1_input", 1000, 1, 114),
            ("amdgpu", "power1_average", 1_000_000, 0, 100),
            ("nvme", "temp1_input", 1000, 0, 114),
        ):
            chips = self.groups.get(name, [])
            if len(chips) != 1 or number(chips[0] / leaf, scale, low, high) is None:
                return False
        return True

    def fan_interface(self):
        family, oldest = BIOS.get(self.board, ("", 0))
        version = re.fullmatch(family + r"(\d{4}).*", self.bios) if family else None
        return (platform.system() == "Linux" and self.steamos and self.vendor == "Valve"
                and version is not None and int(version[1]) >= oldest
                and self.fan is not None and (self.fan / "fan1_target").is_file()
                and os.access(self.fan / "fan1_target", os.W_OK))

    def fault_free(self):
        flag = self.fan / "fan1_fault" if self.fan else None
        return flag is not None and (not flag.exists() or read(flag) == "0")
