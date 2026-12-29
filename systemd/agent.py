"""Run only from systemd's private runtime copy, independently of Decky."""
import importlib.util
import hashlib
import inspect
import io
import os
import socket
import sys
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from coresense.control import FanCurve, MAX_RPM, MIN_RPM, atomic_json, settings
from coresense.hardware import Hardware
from coresense.platform_control import (
    GUARD, NATIVE, PID_HASH, PROFILES, RUN, SCRIPT, STOCK, SUPPORTED, TIMER, boot, ctl,
    lease_lock, prop, receipt, same_awake_period, stock_matches, valid_lease,
)


def notify(message):
    address = os.environ["NOTIFY_SOCKET"]
    if address.startswith("@"):
        address = "\0" + address[1:]
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.connect(address)
        sock.sendall(message.encode())


def release(hw):
    if not hw.fan_interface():
        raise RuntimeError("La interfaz de recuperación no está disponible")
    # Valve's ABI in F7A >= 0106 (LCD) and F7G >= 0007 (OLED): zero here returns ownership to the EC.
    # Never use this value as an RPM demand, PWM value or on another board.
    (hw.fan / "fan1_target").write_text("0\n")


def restore():
    if prop(GUARD, "ActiveState") not in ("inactive", "failed"):
        raise RuntimeError("Esperando la parada de CoreSense")
    state = prop(NATIVE, "ActiveState")
    if state not in ("active", "inactive", "failed"):
        raise RuntimeError("SteamOS está cambiando de estado")
    if state != "active":
        hw = Hardware()
        release(hw)
        sensors = hw.sample()
        if None in sensors.values() or not hw.fault_free() or not hw.native_inputs_ready():
            raise RuntimeError("El EC conserva el control hasta que vuelvan los sensores")
    # Replace a queued native stop even if the original PID is still active.
    ctl("start", NATIVE)
    # Valve uses Type=simple: a successful start job precedes sensor initialization.
    pid = prop(NATIVE, "MainPID")
    if not pid.isdecimal() or int(pid) == 0:
        raise RuntimeError("SteamOS todavía no tiene un proceso de ventilación")
    time.sleep(3)
    if prop(NATIVE, "SubState") != "running" or prop(NATIVE, "MainPID") != pid:
        raise RuntimeError("El controlador de SteamOS todavía no responde")


def reconcile():
    handover = RUN / "handover.json"
    if not handover.exists() and prop(TIMER, "ActiveState") == "inactive":
        return  # Preflight under systemd. No ownership was transferred.
    with lease_lock():
        if handover.exists():
            session = receipt("handover.json").get("session")
            lease = receipt("lease.json")
            state = prop(GUARD, "ActiveState")
            now = boot()
            if (state in ("activating", "active") and valid_lease(lease, session, now)
                    and same_awake_period(lease, now)):
                return
            # Cancel even a pending start that never reached ExecStart. The
            # guard's post-stop queues this service asynchronously.
            (RUN / "lease.json").unlink(missing_ok=True)
            ctl("stop", GUARD)
            restore()
            handover.unlink()
        ctl("stop", "--no-block", TIMER)


def load_valve(board):
    source = SCRIPT.read_bytes()
    script_hash = hashlib.sha256(source).hexdigest()
    if not stock_matches(board, script_hash):
        raise RuntimeError("Controlador de Valve desconocido")
    profile = PROFILES[board].read_bytes()
    if hashlib.sha256(profile).hexdigest() != SUPPORTED[script_hash][0][board]:
        raise RuntimeError("Cambió el perfil de Valve")
    if script_hash in PID_HASH:
        pid_source = (STOCK / "PID.py").read_bytes()
        if hashlib.sha256(pid_source).hexdigest() != PID_HASH[script_hash]:
            raise RuntimeError("Cambió el módulo PID de Valve")
        spec = importlib.util.spec_from_file_location("PID", STOCK / "PID.py")
        pid = importlib.util.module_from_spec(spec)
        exec(compile(pid_source, str(STOCK / "PID.py"), "exec"), pid.__dict__)
        sys.modules["PID"] = pid
    spec = importlib.util.spec_from_file_location("valve_fancontrol", SCRIPT)
    valve = importlib.util.module_from_spec(spec)
    # Execute exactly the verified bytes, independently of any cached pyc.
    exec(compile(source, str(SCRIPT), "exec"), valve.__dict__)
    # Check call shapes without constructing a Fan or FanController: their
    # constructors can change the fan target.
    inspect.signature(valve.DmiId).bind()
    inspect.signature(valve.FanController).bind(config_file=str(PROFILES[board]), dmi=None)
    inspect.signature(valve.Fan.set_speed).bind(None, 2200)
    inspect.signature(valve.FanController.loop_control).bind(None)
    return valve, profile


def run():
    hw = Hardware()
    initial = receipt("lease.json")
    session = initial.get("session")
    now = boot()
    if (not valid_lease(initial, session, now) or not same_awake_period(initial, now)
            or receipt("handover.json").get("session") != session
            or prop(TIMER, "ActiveState") != "active" or not hw.fan_interface()
            or not hw.native_inputs_ready() or not hw.fault_free() or None in hw.sample().values()
            or prop(NATIVE, "ActiveState") != "inactive"):
        raise RuntimeError("El dispositivo perdió las condiciones de activación")
    valve, profile = load_valve(hw.board)
    demand = FanCurve()
    native_set = valve.Fan.set_speed
    target = hw.fan / "fan1_target"
    identity = target.stat()
    stalled_since = None
    last_command = 0

    def current_lease():
        lease = receipt("lease.json")
        now = boot()
        if not valid_lease(lease, session, now) or not same_awake_period(lease, now):
            raise RuntimeError("Sesión terminada, suspendida o sin latido de Decky")
        return lease, now

    def set_speed(fan, native_rpm):
        nonlocal stalled_since, last_command
        lease, now = current_lease()
        if (Path(fan.fan_path).resolve() != hw.fan or not fan.has_std_bios
                or fan.max_speed != 7300 or not hw.fault_free()):
            raise RuntimeError("Cambió el ventilador o su interfaz")
        sample = hw.sample()
        floor = demand.update(sample["cpu"], sample["gpu"], sample["rpm"],
                              settings(lease["settings"]), now, native_rpm,
                              lease.get("app", 0), lease.get("hint"))
        # A stopped fan is expected after Valve's own idle request (below MIN_RPM).
        if last_command >= MIN_RPM and sample["rpm"] < max(1000, last_command * 0.55):
            if stalled_since is None:
                stalled_since = now
            if now - stalled_since >= 6:
                raise RuntimeError("El tacómetro no confirma el giro")
        else:
            stalled_since = None
        # The pinned Valve setters compute hysteresis and write the result via
        # one text-mode open. Stage that result so a pause inside Valve code
        # cannot send a demand after the lease has expired.
        with io.StringIO() as pending:
            def stage(path, mode, *, encoding):
                if mode != "w" or Path(path).resolve(strict=True) != target:
                    raise RuntimeError("Cambió el destino de la orden de RPM")
                return nullcontext(pending)

            valve.open = stage
            try:
                native_set(fan, native_rpm)
            finally:
                del valve.open
            # Valve's hysteresis keeps up to 700 RPM of excess on the way down: it applies to
            # Valve's demand only, not to CoreSense's, which is already steady.
            command = max(int(pending.getvalue()), floor)
        # floor 0: below the user's range Valve decides alone, including its idle stop.
        if not (MIN_RPM if floor else 0) <= command <= MAX_RPM:
            raise RuntimeError("Demanda de Valve fuera del rango de control")
        payload = str(command).encode("ascii")
        with lease_lock():
            # Open without truncation and bind the check and write to the
            # same underlying device. Revocation uses the same lock.
            fd = os.open(Path(fan.fan_path) / "fan1_target",
                         os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0))
            try:
                if not os.path.samestat(identity, os.fstat(fd)) or not hw.fault_free():
                    raise RuntimeError("Cambió el ventilador o su interfaz")
                current_lease()
                if os.write(fd, payload) != len(payload):
                    raise OSError("Escritura de RPM incompleta")
            finally:
                os.close(fd)
        last_command = command
        atomic_json(RUN / "status.json", {"session": session, "time": now,
                                         "floor": floor, "command": command, "app": demand.app,
                                         "full": demand.full,
                                         "hold": round(demand.hold) if demand.hold else None})
        notify("WATCHDOG=1")

    valve.Fan.set_speed = set_speed
    with tempfile.NamedTemporaryFile(dir=RUN, suffix=".yaml", delete=False) as snapshot:
        profile_path = Path(snapshot.name)
    try:
        profile_path.write_bytes(profile)
        current_lease()
        controller = valve.FanController(config_file=str(profile_path), dmi=valve.DmiId())
    finally:
        profile_path.unlink(missing_ok=True)
    notify("READY=1\nWATCHDOG=1")
    controller.loop_control()


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "run":
        run()
    elif action == "release":
        if receipt("handover.json").get("session") and prop(NATIVE, "ActiveState") in ("inactive", "failed"):
            release(Hardware())
    elif action == "reconcile":
        reconcile()
    elif action == "preflight":
        load_valve(Hardware().board)
    else:
        raise SystemExit(2)
