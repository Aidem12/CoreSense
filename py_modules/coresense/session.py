import os
import re
import secrets
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from .control import atomic_json
from .platform_control import (
    GUARD, HOST_ENV, NATIVE, RESTORE, RUN, TIMER, UNITS, available, boot, ctl, lease_lock,
    prop, receipt, same_awake_period, valid_lease,
)


def configured_watchdog(unit_text):
    """True if the unit sets a finite, non-zero WatchdogSec= in its [Service] section."""
    section = ""
    value = None
    for line in unit_text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line
        elif section == "[Service]" and line.startswith("WatchdogSec="):
            value = line.split("=", 1)[1].strip()
    return bool(value) and re.fullmatch(r"[1-9]\d*(ms|s|min)?", value) is not None


def private_dir(path):
    path.mkdir(mode=0o700, exist_ok=True)
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o077:
        raise RuntimeError("Directorio de recuperación sin permisos privados")


def install_runtime_file(source, dest, mode=0o600):
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(source.read_bytes())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.chmod(tmp, mode)
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


class Suspended(RuntimeError):
    """The console slept during the session. Expected: control is simply taken again."""


class Session:
    def __init__(self, plugin_dir):
        self.plugin_dir = Path(plugin_dir)
        self.key = None
        self.started = 0
        self.awake = {}       # tells a sleep apart from a controller that stopped answering
        self.confirmed = False

    def prepare(self, hw):
        reason = available(hw)
        if reason:
            raise RuntimeError(reason)
        units = (RESTORE, TIMER, GUARD)
        for name in units:
            source = self.plugin_dir / "systemd" / name
            dest = UNITS / name
            if dest.is_symlink() or (dest.exists() and dest.read_bytes() != source.read_bytes()):
                raise RuntimeError("Hay otra definición de la unidad temporal. Revisa la recuperación y reinicia SteamOS.")
        package = RUN / "coresense"
        private_dir(package)
        for name in ("__init__.py", "control.py", "hardware.py", "platform_control.py"):
            install_runtime_file(Path(__file__).parent / name, package / name)
        install_runtime_file(self.plugin_dir / "systemd/agent.py", RUN / "agent.py")
        for name in units:
            install_runtime_file(self.plugin_dir / "systemd" / name, UNITS / name, 0o644)
        ctl("daemon-reload")
        for unit in units:
            if (prop(unit, "LoadState") != "loaded" or prop(unit, "FragmentPath") != str(UNITS / unit)
                    or prop(unit, "DropInPaths") or prop(unit, "NeedDaemonReload") != "no"):
                raise RuntimeError("systemd no reconoce la unidad de recuperación prevista")
        # systemd reports WatchdogUSec=0 until a service has started, so check the
        # loaded fragment here and the live value once the agent confirms (tick).
        if not configured_watchdog((UNITS / GUARD).read_text(encoding="utf8")):
            raise RuntimeError("El watchdog está desactivado")
        if (RESTORE not in prop(TIMER, "Triggers").split()
                or TIMER not in prop(GUARD, "BindsTo").split()
                or TIMER not in prop(GUARD, "After").split()):
            raise RuntimeError("Falta la dependencia de recuperación")
        subprocess.run(["/usr/bin/python3", "-IB", str(RUN / "agent.py"), "preflight"],
                       env=HOST_ENV, check=True, capture_output=True, timeout=8)
        # A marker-free invocation under PID 1 must actually complete. This
        # checks the recovery executable and service permissions before takeover.
        ctl("start", RESTORE)
        if prop(RESTORE, "Result") != "success":
            raise RuntimeError("La comprobación del servicio de recuperación falló")

    def begin(self, hw, config, app=0, hint=None):
        if self.key is not None:
            raise RuntimeError("La sesión ya está iniciada")
        if not hw.fan_interface():
            raise RuntimeError("Interfaz del ventilador incompatible")
        private_dir(RUN)
        try:
            with lease_lock():
                previous = receipt("lease.json")
                if (RUN / "handover.json").exists() or valid_lease(previous, previous.get("session"), boot()):
                    raise RuntimeError("Otra sesión conserva el control")
                self.prepare(hw)
                self.key = secrets.token_hex(16)
                self.confirmed = False
                # The timer may outlive this process at any following line.
                ctl("start", TIMER)
                if prop(TIMER, "ActiveState") != "active" or prop(TIMER, "SubState") != "waiting":
                    raise RuntimeError("No se pudo armar la recuperación independiente")
                if prop(NATIVE, "SubState") != "running":
                    raise RuntimeError("SteamOS dejó de controlar el ventilador")
                atomic_json(RUN / "handover.json", {"session": self.key})
                self.started = boot()
                self.awake = {"sleep_offset": self.started - time.monotonic()}
                atomic_json(RUN / "lease.json", {"session": self.key, "time": self.started, **self.awake,
                                                "settings": config, "app": app, "hint": hint})
                ctl("start", "--no-block", GUARD)
        except BaseException:
            if self.key is not None:
                self.end()
            raise

    def heartbeat(self, config, app=0, hint=None):
        with lease_lock():
            previous = receipt("lease.json")
            now = boot()
            if not valid_lease(previous, self.key, now) or not same_awake_period(previous, now):
                raise RuntimeError("Caducó o se revocó el permiso de control")
            atomic_json(RUN / "lease.json", {**previous, "time": now, "settings": config,
                                            "app": app, "hint": hint})

    def tick(self, config, app=0, hint=None):
        now = boot()
        if self.awake and not same_awake_period(self.awake, now):
            raise Suspended("La consola estuvo en suspensión")
        status = receipt("status.json")
        if status.get("session") == self.key and 0 <= now - status["time"] <= 8:
            if not self.confirmed and prop(GUARD, "WatchdogUSec") in ("", "0", "infinity"):
                raise RuntimeError("El watchdog del servicio no está activo. Recuperando SteamOS.")
            self.confirmed = True
        elif self.confirmed or now - self.started > 12:
            raise RuntimeError("Se perdió la respuesta del controlador. Recuperando SteamOS.")
        self.heartbeat(config, app, hint)
        return status if self.confirmed else {}

    def end(self):
        if self.key is None:
            return
        try:
            with lease_lock():
                owner = receipt("lease.json").get("session")
                if receipt("handover.json").get("session") != self.key or owner not in (None, self.key):
                    return
                try:
                    (RUN / "lease.json").unlink(missing_ok=True)
                finally:
                    try:
                        ctl("stop", "--no-block", GUARD)
                    finally:
                        # Covers cancellation before the guard's ExecStart.
                        ctl("start", "--no-block", RESTORE)
        finally:
            self.key = None
            self.confirmed = False
