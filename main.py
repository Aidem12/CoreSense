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

from coresense import prefs as preferences
from coresense.games import load_profiles, running_app, save_profiles
from coresense.control import DEFAULTS, atomic_json, saved_settings, settings
from coresense.hardware import Hardware
from coresense.overlay import Overlay
from coresense.platform_control import PERMANENT, available, force_restore, journal, native_active
from coresense.session import Session

PROBE_IDLE = 15      # seconds between availability checks while control is not wanted
PROBE_WAITING = 3    # ... while the user wants control and it is not running
BACKOFF = (5, 15, 30, 60, 120, 300)
STEAM_TOOK_OVER = ("SteamOS retomó el control del ventilador (por ejemplo, al aplicar sus ajustes). "
                   "CoreSense lo recupera automáticamente.")
CHECKING = "Comprobando disponibilidad"
APP_EVERY = 5      # seconds between running-game checks


class Plugin:
    async def _main(self):
        self.lock = asyncio.Lock()
        folder = Path(decky.DECKY_PLUGIN_SETTINGS_DIR)
        self.file = folder / "settings.json"
        self.prefs_file = folder / "preferences.json"
        try:
            self.config = saved_settings(json.loads(self.file.read_text()))
        except (ValueError, OSError):
            self.config = DEFAULTS.copy()
        self.prefs = preferences.load(self.prefs_file)
        self.profiles_file = folder / "profiles.json"
        self.profiles = load_profiles(self.profiles_file)
        self.app = 0
        self.app_known = False   # no notification for a game already running at start
        self.next_app_check = 0
        self.hw = Hardware()
        self.session = Session(Path(__file__).resolve().parent)
        self.overlay = Overlay(folder / "steam-overlay.conf")
        self.overlay_found = False
        self.history = deque(maxlen=90)
        self.snapshot = self.hw.sample()
        self.reason = CHECKING
        self.error = ""
        self.last_stop = ""
        self.status = {}
        self.next_probe = 0
        # What the user asked for. It survives interruptions; the loop re-engages.
        self.wanted = self.prefs["auto_start"]
        self.retry_at = 0
        self.failures = 0
        self.confirmed_at = None
        self.task = asyncio.create_task(self._loop())

    # ----- background loop -------------------------------------------------
    async def _loop(self):
        while True:
            async with self.lock:
                try:
                    await self._step()
                except Exception as exc:
                    self.error = str(exc)
                    if self.session.key:
                        await self._lost(str(exc))
                await self._sync_overlay()
            await asyncio.sleep(1)

    async def _announce(self, app, previous):
        """Tell the panel which curve applies after a game starts or closes."""
        curve = self.effective()
        emit = getattr(decky, "emit", None)
        if emit:
            with contextlib.suppress(Exception):
                await emit("curve_changed", app, previous, str(app) in self.profiles,
                           curve["low"], curve["high"])

    def effective(self):
        """Curve in use: the running game's profile, otherwise the global one."""
        return self.profiles.get(str(self.app), self.config)

    async def _step(self):
        now = time.monotonic()
        if now >= self.next_app_check:
            self.next_app_check = now + APP_EVERY
            try:
                app = await asyncio.to_thread(running_app)
            except OSError:
                app = 0
            previous, self.app = self.app, app
            if self.app_known and app != previous and self.wanted:
                await self._announce(app, previous)
            self.app_known = True
        if not self.session.key and now >= self.next_probe:
            try:
                self.hw.discover()
                self.reason = await asyncio.to_thread(available, self.hw)
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                self.reason = str(exc) or "No se pudo comprobar la disponibilidad"
            self.next_probe = now + (PROBE_WAITING if self.wanted else PROBE_IDLE)
        self.snapshot = self.hw.sample()
        self.history.append({"time": round(time.time()), **self.snapshot})
        if self.session.key:
            if None in self.snapshot.values() or not self.hw.fault_free():
                raise RuntimeError("Se perdió un sensor o el ventilador indica un fallo")
            self.status = self.session.tick(self.effective())
            if self.session.confirmed:
                self.confirmed_at = self.confirmed_at or now
                if now - self.confirmed_at > 60:
                    self.failures = 0
        elif self.wanted and self.reason == "" and now >= self.retry_at:
            await self._engage()

    async def _engage(self):
        self.error = ""
        try:
            await asyncio.to_thread(self.session.begin, self.hw, self.effective())
            self.reason = ""
            self.last_stop = ""
            self.confirmed_at = None
        except Exception as exc:
            self.error = str(exc) or "No se pudo activar el control automático"
            self._schedule_retry()
            raise

    def _schedule_retry(self):
        self.retry_at = time.monotonic() + BACKOFF[min(self.failures, len(BACKOFF) - 1)]
        self.failures += 1
        self.reason = CHECKING
        self.next_probe = 0

    async def _lost(self, message):
        """The running session failed: return control, then explain why."""
        await self._stop()
        try:
            steam = await asyncio.to_thread(native_active)
        except Exception:
            steam = False
        self.last_stop = STEAM_TOOK_OVER if steam else message
        self.error = "" if steam else message
        if self.wanted:
            self._schedule_retry()

    async def _stop(self):
        self.status = {}
        self.confirmed_at = None
        self.next_probe = time.monotonic() + 2
        self.reason = CHECKING
        try:
            await asyncio.to_thread(self.session.end)
        except Exception as exc:
            self.error = f"Recuperación solicitada al supervisor: {exc}"

    async def _sync_overlay(self):
        try:
            self.overlay_found = await asyncio.to_thread(
                self.overlay.sync, self.prefs["overlay"], self.hw.tdp())
        except Exception:
            self.overlay_found = False

    # ----- frontend API ----------------------------------------------------
    async def get_state(self):
        async with self.lock:
            now = time.monotonic()
            waiting = self.wanted and not self.session.key
            profile = str(self.app) in self.profiles
            return {"settings": self.effective().copy(), "global_settings": self.config.copy(),
                    "app": self.app, "has_profile": profile,
                    "profiles": sorted(int(key) for key in self.profiles),
                    "model": self.hw.model,
                    "sample": self.snapshot, "history": list(self.history),
                    "wanted": self.wanted, "enabled": bool(self.session.key),
                    "active": self.session.confirmed,
                    "supported": self.reason not in PERMANENT,
                    "reason": self.reason, "error": self.error, "last_stop": self.last_stop,
                    "retry_in": max(0, round(self.retry_at - now)) if waiting else 0,
                    "floor": self.status.get("floor"), "command": self.status.get("command"),
                    "tdp": self.hw.tdp(),
                    "prefs": self.prefs, "overlay_found": self.overlay_found,
                    "overlay_active": self.overlay.active}

    async def save_settings(self, values):
        """Save the curve in use: the running game's profile if it has one, else the global curve."""
        config = settings(values)
        async with self.lock:
            key = str(self.app)
            if key in self.profiles:
                self.profiles = {**self.profiles, key: config}
                save_profiles(self.profiles_file, self.profiles)
            else:
                atomic_json(self.file, config)
                self.config = config
            return config.copy()

    async def set_profile(self, enabled):
        """Give the running game its own curve (a copy of the global one) or remove it."""
        if type(enabled) is not bool:
            raise ValueError("Valor de perfil inválido")
        async with self.lock:
            if not self.app:
                raise ValueError("No hay ningún juego en marcha")
            key = str(self.app)
            profiles = dict(self.profiles)
            if enabled:
                profiles.setdefault(key, self.config.copy())
            else:
                profiles.pop(key, None)
            save_profiles(self.profiles_file, profiles)
            self.profiles = profiles

    async def delete_profile(self, appid):
        if type(appid) is not int:
            raise ValueError("Juego inválido")
        async with self.lock:
            profiles = {k: v for k, v in self.profiles.items() if k != str(appid)}
            save_profiles(self.profiles_file, profiles)
            self.profiles = profiles

    async def save_preferences(self, values):
        async with self.lock:
            self.prefs = preferences.save(self.prefs_file, values)
            await self._sync_overlay()
            return self.prefs

    async def set_enabled(self, enabled):
        if type(enabled) is not bool:
            raise ValueError("Valor de activación inválido")
        async with self.lock:
            self.error = ""
            self.last_stop = ""
            self.wanted = enabled
            self.failures = 0
            self.retry_at = 0
            if enabled and not self.session.key:
                self.hw.discover()
                self.reason = await asyncio.to_thread(available, self.hw)
                self.next_probe = time.monotonic() + PROBE_WAITING
                if self.reason == "":
                    await self._engage()
            if not enabled and self.session.key:
                await self._stop()

    async def recover(self):
        """Emergency: give the fan back to SteamOS even if the session is unknown."""
        async with self.lock:
            self.wanted = False
            if self.session.key:
                await self._stop()
                return True
            return await asyncio.to_thread(force_restore)

    async def get_log(self):
        return await asyncio.to_thread(journal, 40)

    async def _unload(self):
        if hasattr(self, "task"):
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.task
            async with self.lock:
                await self._stop()
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(self.overlay.restore)

    async def _uninstall(self):
        await self._unload()
