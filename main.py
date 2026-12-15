import asyncio
import contextlib
import json
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

import decky

_PY_MODULES = str(Path(__file__).resolve().parent / "py_modules")
if _PY_MODULES not in sys.path:
    sys.path.insert(0, _PY_MODULES)

from thermal_guardian.control import DEFAULTS, atomic_json, settings
from thermal_guardian.hardware import Hardware
from thermal_guardian.platform_control import available
from thermal_guardian.session import Session


class Plugin:
    async def _main(self):
        self.lock = asyncio.Lock()
        self.file = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "settings.json"
        try:
            self.config = settings(json.loads(self.file.read_text()))
        except (ValueError, OSError):
            self.config = DEFAULTS.copy()
        self.hw = Hardware()
        self.session = Session(Path(__file__).resolve().parent)
        self.history = deque(maxlen=90)
        self.snapshot = self.hw.sample()
        self.reason = "Comprobando disponibilidad"
        self.error = ""
        self.status = {}
        self.next_probe = 0
        self.task = asyncio.create_task(self._loop())

    async def _loop(self):
        while True:
            async with self.lock:
                try:
                    if not self.session.key and time.monotonic() >= self.next_probe:
                        try:
                            self.hw.discover()
                            self.reason = await asyncio.to_thread(available, self.hw)
                        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                            self.reason = str(exc) or "No se pudo comprobar la disponibilidad"
                        self.next_probe = time.monotonic() + 15
                    self.snapshot = self.hw.sample()
                    self.history.append({"time": round(time.time()), **self.snapshot})
                    if self.session.key:
                        if None in self.snapshot.values() or not self.hw.fault_free():
                            raise RuntimeError("Se perdió un sensor o el ventilador indica un fallo")
                        self.status = self.session.tick(self.config)
                except Exception as exc:
                    self.error = str(exc)
                    if self.session.key:
                        await self._stop()
            await asyncio.sleep(1)

    async def _stop(self):
        self.status = {}
        self.next_probe = 0
        self.reason = "Comprobando disponibilidad"
        try:
            await asyncio.to_thread(self.session.end)
        except Exception as exc:
            self.error = f"Recuperación solicitada al supervisor: {exc}"

    async def get_state(self):
        async with self.lock:
            return {"settings": self.config.copy(), "model": self.hw.model,
                    "sample": self.snapshot, "history": list(self.history),
                    "enabled": bool(self.session.key), "active": self.session.confirmed,
                    "reason": self.reason, "error": self.error, "floor": self.status.get("floor")}

    async def save_settings(self, values):
        config = settings(values)
        async with self.lock:
            atomic_json(self.file, config)
            self.config = config
            return config.copy()

    async def set_enabled(self, enabled):
        if type(enabled) is not bool:
            raise ValueError("Valor de activación inválido")
        async with self.lock:
            self.error = ""
            if enabled and not self.session.key:
                try:
                    await asyncio.to_thread(self.session.begin, self.hw, self.config)
                    self.reason = ""
                except Exception as exc:
                    self.error = str(exc) or "No se pudo activar el control automático"
                    self.reason = "Comprobando disponibilidad"
                    self.next_probe = 0
                    raise
            if not enabled:
                await self._stop()

    async def _unload(self):
        if hasattr(self, "task"):
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.task
            async with self.lock:
                await self._stop()

    async def _uninstall(self):
        await self._unload()
