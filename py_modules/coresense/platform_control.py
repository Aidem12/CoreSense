"""SteamOS capability checks. No hardware writes in this module."""
import hashlib
import json
import os
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

RUN = Path("/run/coresense")
NATIVE = "jupiter-fan-control.service"
GUARD = "coresense-fan.service"
RESTORE = "coresense-restore.service"
TIMER = "coresense-restore.timer"
STOCK = Path("/usr/share/jupiter-fan-control")
SCRIPT = STOCK / "fancontrol.py"
PROFILES = {"Jupiter": STOCK / "jupiter-config.yaml", "Galileo": STOCK / "galileo-config.yaml"}
UNITS = Path("/run/systemd/system")
SYSTEMCTL = "/usr/bin/systemctl"
LEASE_SECONDS = 7
HOST_ENV = {"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C"}

# Script, profile of each board and unit must belong to the same Valve source revision.
PROFILE_A = {"Jupiter": "ef24ce0d56ed8f29bb8c29f12a12a6f9e4ccee3cb73d480943abdc4fa4af1908",
             "Galileo": "c58850df536501f8b59b91e05529f48986e1f54f987142d2c6a3266b7dafb968"}
PROFILE_B = {"Jupiter": "cf75c1c44b92780064644c321af56ee307aa907cb1763ee6e09633a8a965ff00",
             "Galileo": "b28a614c83e65ee325971e4e4f485fd62082d09ff7e6df4c8ce166a793dfbb6f"}
UNIT_A = "009987dafb8239f7ca27236b0f8570b9ce1d9aaefccb74aab02601b5f846b3c9"
UNIT_B = "da312e2ff6e8a7eff825171aeaa9d957addaa8323a8f8ab3efe43d682d740fc6"
SUPPORTED = {
    "638e1dfa109d580cd3d618b264240f1f72fb064b53108d3729f1b29a1b5baeeb": (PROFILE_A, UNIT_A),
    "0f563eecfd195fd4f48ab0d385ab5756c1653912a84e577242f0af473c120abb": (PROFILE_A, UNIT_B),
    "61da17758ae64853b9a4ab02e91f14ebdf8c832495e319df07c3a2f79c4ebac1": (PROFILE_B, UNIT_B),
    "87063d7194e3fc5bb46f9041f43ae91c8c506b943a1cda74e5d2bc8f8eb7d019": (PROFILE_B, UNIT_B),
    "7568c994d3213f3741c702994f846fd5a9bfee5317aaaf2a2f5b6e175e958a53": (PROFILE_B, UNIT_B),
}
PID_HASH = {
    "638e1dfa109d580cd3d618b264240f1f72fb064b53108d3729f1b29a1b5baeeb": "7a2de377b0de560d5df4cdd863d7b5a10d08cd8e1ba8ca28efed4c7a2f464df3",
    "0f563eecfd195fd4f48ab0d385ab5756c1653912a84e577242f0af473c120abb": "b548a9bbc8b1feb191a41fc98207faebae2a5be9898a9bd24c888f43cd985a06",
    "61da17758ae64853b9a4ab02e91f14ebdf8c832495e319df07c3a2f79c4ebac1": "b548a9bbc8b1feb191a41fc98207faebae2a5be9898a9bd24c888f43cd985a06",
}


STOCK_PROPS = ("FragmentPath", "DropInPaths", "NeedDaemonReload")


def boot():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def ctl(*args):
    proc = subprocess.run([SYSTEMCTL, "--system", *args], env=HOST_ENV, capture_output=True, text=True, timeout=12)
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip()[:240] or "systemd rechazó la operación")
    return proc.stdout.strip()


def prop(unit, name):
    return ctl("show", unit, "-p", name, "--value")


def show(units, names):
    """Properties of several units in a single systemctl call: {unit: {name: value}}."""
    text = ctl("show", *units, "-p", ",".join(names))
    blocks = [dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
              for block in text.split("\n\n") if block.strip()]
    if len(blocks) != len(units) or any(set(names) - set(block) for block in blocks):
        raise RuntimeError("systemd dio una respuesta incompleta")
    return dict(zip(units, blocks))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stock_matches(board, script_hash=None, native=None):
    if native is None:
        native = show([NATIVE], STOCK_PROPS)[NATIVE]
    fragment = Path(native["FragmentPath"])
    if script_hash is None:
        script_hash = digest(SCRIPT)
    profiles, unit = SUPPORTED.get(script_hash, ({}, None))
    return (fragment == Path("/usr/lib/systemd/system") / NATIVE
            and not native["DropInPaths"]
            and native["NeedDaemonReload"] == "no"
            and board in profiles and digest(PROFILES[board]) == profiles[board]
            and digest(fragment) == unit
            and (script_hash not in PID_HASH or digest(STOCK / "PID.py") == PID_HASH[script_hash]))


NO_DECK = "Se requiere SteamOS en una Steam Deck con BIOS compatible e interfaz de RPM."
NO_ROOT = "Faltan permisos de Decky o el supervisor systemd."
NO_VERSION = "Versión o personalización del controlador de Valve sin soporte."
# Reasons that will not clear by waiting. Other reasons are retried.
PERMANENT = (NO_DECK, NO_ROOT, NO_VERSION)
JOURNAL_UNITS = (GUARD, RESTORE, NATIVE)
OTHERS = (GUARD, RESTORE, TIMER, "fancontrol.service", "thinkfan.service", "coolercontrold.service")


def available(hw):
    if not hw.fan_interface():
        return NO_DECK
    if None in hw.sample().values() or not hw.fault_free() or not hw.native_inputs_ready():
        return "Falta un sensor válido o el ventilador indica un fallo."
    if os.geteuid() != 0 or not Path("/run/systemd/system").is_dir():
        return NO_ROOT
    units = show([NATIVE, *OTHERS], ("ActiveState", "SubState", *STOCK_PROPS))
    native = units[NATIVE]
    if not stock_matches(hw.board, native=native):
        return NO_VERSION
    if native["ActiveState"] != "active" or native["SubState"] != "running":
        return "Activa el control actualizado del ventilador de SteamOS."
    states = [units[unit]["ActiveState"] for unit in OTHERS]
    if any(state in ("active", "activating", "deactivating", "reloading") for state in states):
        return "Hay un servicio de ventilación o recuperación en uso."
    if any(state not in ("inactive", "failed") for state in states):
        return "No se pudo determinar el estado de los servicios de ventilación."
    return ""


def native_active():
    """True when SteamOS's own fan service is running again."""
    return prop(NATIVE, "ActiveState") in ("active", "activating")


# The recovery timer checks a healthy session every 15 s; these lines carry no news.
ROUTINE = ("Starting Return fan ownership", "Finished Return fan ownership",
           RESTORE + ": Deactivated successfully", RESTORE + ": Consumed")


def interesting(lines):
    return [line for line in lines if not any(mark in line for mark in ROUTINE)]


def journal(lines=40):
    """Recent log lines of the fan services, for the panel, without routine checks."""
    units = [arg for unit in JOURNAL_UNITS for arg in ("-u", unit)]
    proc = subprocess.run(["/usr/bin/journalctl", "-b", "--no-pager", "-o", "short", "-n", "400", *units],
                          env=HOST_ENV, capture_output=True, text=True, timeout=8)
    text = proc.stdout if proc.returncode == 0 else proc.stderr
    return [line[:220] for line in interesting(text.splitlines())[-lines:]]


def force_restore():
    """Stop the adaptive service if it is loaded and ask for the recovery unit."""
    if prop(GUARD, "LoadState") != "loaded":
        return False
    try:
        ctl("stop", "--no-block", GUARD)
    finally:
        ctl("start", "--no-block", RESTORE)
    return True


def receipt(name):
    try:
        data = json.loads((RUN / name).read_text())
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


@contextmanager
def lease_lock():
    # SteamOS only. Both the Decky process and systemd agent use this stable
    # inode, separate from the JSON document replaced by each heartbeat.
    import fcntl
    with (RUN / "lease.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def valid_lease(data, session, now):
    stamp = data.get("time")
    return (bool(session) and data.get("session") == session
            and type(stamp) in (float, int) and 0 <= now - stamp < LEASE_SECONDS)


def same_awake_period(data, now):
    offset = data.get("sleep_offset")
    return type(offset) in (float, int) and abs(now - time.monotonic() - offset) <= 0.5
