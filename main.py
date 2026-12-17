import asyncio
import json
import os
import subprocess
import time

import decky  # provided by Decky Loader

from ultramax import crashlog
from ultramax.adaptive import AutoController
from ultramax.gamescope_fps import FpsMonitor
from ultramax.metrics import Metrics
from ultramax.safety import ThermalGuard, limit_mode, read_health
from ultramax.tuning import PRESET_LABELS, PRESETS, Tuner

SETTINGS = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
STATE = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "state.json")
HEARTBEAT = os.path.join(decky.DECKY_PLUGIN_RUNTIME_DIR, "heartbeat")
LOCKOUT = os.path.join(decky.DECKY_PLUGIN_RUNTIME_DIR, "lockout.json")
GUARDIAN = os.path.join(decky.DECKY_PLUGIN_DIR, "py_modules", "ultramax", "guardian.py")
CRASH_DIR = os.path.join(decky.DECKY_PLUGIN_LOG_DIR, "crash")
CLEAN_ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}  # no PyInstaller LD_LIBRARY_PATH

DEFAULTS = {
    "enabled": False,       # master switch, off until the user turns it on
    "default_mode": "auto",  # preset used for games without their own profile
    "profiles": {},         # appid -> {"mode": preset|"default", "name": str}
}


def _load_settings():
    try:
        with open(SETTINGS) as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    for k, v in DEFAULTS.items():
        s.setdefault(k, v if not isinstance(v, dict) else dict(v))
    return s


class Plugin:
    async def _main(self):
        crashlog.init(CRASH_DIR, context=self._snapshot, attach_to=decky.logger)
        crashlog.install_asyncio_handler(asyncio.get_event_loop())
        try:
            await self._start()
        except Exception:
            crashlog.crash("plugin startup")
            raise

    def _snapshot(self):
        snap = {"settings": getattr(self, "settings", None), "active_mode": getattr(self, "active_mode", None),
                "app_id": getattr(self, "app_id", None)}
        try:
            snap["applied_tweaks"] = self.tuner.applied()
            snap["safety"] = self._safety_status()
            snap["auto"] = self.auto.status()
            snap["hardware"] = self.metrics.read()
        except Exception as e:  # noqa: BLE001
            snap["partial"] = repr(e)
        return snap

    async def _start(self):
        self.settings = _load_settings()
        self.tuner = Tuner(STATE)
        self.metrics = Metrics()
        self.fps = FpsMonitor(decky.logger)
        self.app_id = 0
        self.app_name = ""
        self.last_errors = []
        self.active_mode = "off"
        self.auto = AutoController(self.tuner, self.fps, lambda: self.app_id, decky.logger)
        self.guard = ThermalGuard()
        self.health = {}
        self._beat()
        self._start_guardian()
        self.health = read_health()
        self.guard.update(self.health, time.monotonic())  # judge temps before tuning anything
        self.safety_task = asyncio.get_event_loop().create_task(self._safety_loop())
        # Start stock until the frontend reports which game (if any) is running.
        await self._apply()
        decky.logger.info("UltraMax loaded")

    async def _unload(self):
        # Leave the Deck at stock whenever the plugin isn't running.
        self.safety_task.cancel()
        await self.auto.stop()
        self.tuner.revert_all()
        self._stop_guardian()
        decky.logger.info("UltraMax unloaded, tweaks reverted")

    async def _uninstall(self):
        Tuner(STATE).revert_all()
        self._stop_guardian()
        try:
            os.remove(STATE)
        except OSError:
            pass

    # ------------------------------------------------------------ internals

    def _save(self):
        tmp = SETTINGS + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.settings, f, indent=1)
        os.replace(tmp, SETTINGS)

    def _mode_for_current(self):
        if not self.settings["enabled"]:
            return "off"
        if not self.app_id:
            return "off"  # no game running: stay stock to save battery
        prof = self.settings["profiles"].get(str(self.app_id), {})
        mode = prof.get("mode", "default")
        mode = self.settings["default_mode"] if mode == "default" else mode
        mode = limit_mode(mode, self.guard.level)  # thermal guard always wins
        if not getattr(self, "guardian_ok", False):
            # Without the independent backstop, don't touch CPU/GPU clocks.
            mode = limit_mode(mode, "soft")
        return mode

    # ------------------------------------------------------------ safety

    def _beat(self):
        os.makedirs(os.path.dirname(HEARTBEAT), exist_ok=True)
        with open(HEARTBEAT, "w") as f:
            f.write(str(time.time()))

    def _start_guardian(self):
        subprocess.run(["/usr/bin/systemctl", "stop", "ultramax-guardian"], env=CLEAN_ENV, capture_output=True)
        r = subprocess.run(
            ["/usr/bin/systemd-run", "--unit=ultramax-guardian", "--collect", "--quiet",
             "/usr/bin/python3", "-I", GUARDIAN, "--state", STATE, "--heartbeat", HEARTBEAT, "--lockout", LOCKOUT, "--log", os.path.join(CRASH_DIR, "guardian.log")],
            env=CLEAN_ENV, capture_output=True, text=True,
        )
        self.guardian_ok = r.returncode == 0
        if not self.guardian_ok:
            decky.logger.error(f"guardian failed to start: {r.stderr.strip()}")

    def _stop_guardian(self):
        subprocess.run(["/usr/bin/systemctl", "stop", "ultramax-guardian"], env=CLEAN_ENV, capture_output=True)

    def _guardian_alive(self):
        r = subprocess.run(["/usr/bin/systemctl", "is-active", "--quiet", "ultramax-guardian"], env=CLEAN_ENV)
        return r.returncode == 0

    async def _safety_loop(self):
        n = 0
        while True:
            try:
                self._beat()
                now = time.monotonic()
                # Honor a lockout written by the independent guardian.
                try:
                    with open(LOCKOUT) as f:
                        lk = json.load(f)
                    if lk.get("until", 0) > time.time():
                        self.guard._lock(now, lk.get("reason", "guardian lockout"))
                    os.remove(LOCKOUT)
                except (OSError, ValueError):
                    pass
                self.health = read_health()
                before = self.guard.level
                after = self.guard.update(self.health, now)
                n += 1
                if n % 15 == 0:
                    was = self.guardian_ok
                    if not self._guardian_alive():
                        self._start_guardian()  # keep layer 3 running
                    self.guardian_ok = self._guardian_alive()
                    if was != self.guardian_ok:
                        await self._apply()
                if after != before:
                    decky.logger.warning(f"thermal guard {before} -> {after}: {self.guard.reason or 'normal'}")
                    await self._apply()
                    await decky.emit("ultramax_safety", after, self.guard.reason)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                crashlog.crash("safety loop (reverted to stock)")
                decky.logger.error(f"safety loop error: {e}; reverting to stock")
                await self.auto.stop()
                self.tuner.revert_all()
            await asyncio.sleep(1)

    async def _apply(self):
        mode = self._mode_for_current()
        if mode != "auto":
            await self.auto.stop()
        self.active_mode = mode
        self.last_errors = self.tuner.set_preset(mode)
        for e in self.last_errors:
            decky.logger.warning(e)
        if mode == "auto":
            self.auto.start()

    # ------------------------------------------------------------ API

    @crashlog.guarded("get_state")
    async def get_state(self):
        prof = self.settings["profiles"].get(str(self.app_id), {})
        return {
            "enabled": self.settings["enabled"],
            "default_mode": self.settings["default_mode"],
            "app_id": self.app_id,
            "app_name": self.app_name,
            "game_mode": prof.get("mode", "default"),
            "active_mode": self.active_mode,
            "presets": [{"id": k, "label": PRESET_LABELS[k]} for k in PRESETS],
            "tweaks": self.tuner.describe(),
            "errors": self.last_errors,
            "auto": self.auto.status() if self.active_mode == "auto" else None,
            "safety": self._safety_status(),
        }

    def _safety_status(self):
        g = self.guard
        return {
            "level": g.level,
            "reason": g.reason,
            "lockout_s": max(0, int(g.lockout_until - time.monotonic())) if g.level == "lockout" else 0,
            "guardian": bool(getattr(self, "guardian_ok", False)),
            "trips": g.trips,
            "apu_c": self.health.get("apu_c"),
            "bat_c": self.health.get("bat_c"),
        }

    @crashlog.guarded("set_enabled")
    async def set_enabled(self, enabled: bool):
        self.settings["enabled"] = bool(enabled)
        self._save()
        await self._apply()
        return await self.get_state()

    @crashlog.guarded("set_default_mode")
    async def set_default_mode(self, mode: str):
        if mode in PRESETS:
            self.settings["default_mode"] = mode
            self._save()
            await self._apply()
        return await self.get_state()

    @crashlog.guarded("set_game_mode")
    async def set_game_mode(self, mode: str):
        if self.app_id and (mode in PRESETS or mode == "default"):
            key = str(self.app_id)
            if mode == "default":
                self.settings["profiles"].pop(key, None)
            else:
                self.settings["profiles"][key] = {"mode": mode, "name": self.app_name}
            self._save()
            await self._apply()
        return await self.get_state()

    @crashlog.guarded("set_running_app")
    async def set_running_app(self, app_id: int, name: str):
        app_id = int(app_id or 0)
        if app_id != self.app_id:
            self.app_id, self.app_name = app_id, name or ""
            decky.logger.info(f"running app -> {app_id} {name}")
            await self._apply()
        return True

    @crashlog.guarded("revert_now")
    async def revert_now(self):
        self.settings["enabled"] = False
        self._save()
        await self._apply()
        return await self.get_state()

    @crashlog.guarded("get_metrics")
    async def get_metrics(self):
        if self.app_id:
            self.fps.touch(self.app_id)
        m = self.metrics.read()
        m.update(self.fps.stats() if self.app_id else {"fps": None, "fps_low1": None, "frametime_ms": None,
                                                       "fps_available": None, "fps_error": ""})
        m["active_mode"] = self.active_mode
        m["auto"] = self.auto.status() if self.active_mode == "auto" else None
        m["safety"] = self._safety_status()
        return m

    # ------------------------------------------------------------ logs

    async def get_logs(self):
        return {"folder": crashlog.folder(), "files": crashlog.list_files(), "desktop": _desktop_session()}

    async def read_log(self, name: str):
        return crashlog.read_file(name)

    async def clear_logs(self):
        crashlog.clear()
        crashlog.event("info", "logs cleared from the UI")
        return crashlog.list_files()

    async def open_log_folder(self):
        """Desktop Mode only: open the folder in the file manager as the deck user."""
        if not _desktop_session():
            return False
        uid = 1000
        env = dict(CLEAN_ENV, XDG_RUNTIME_DIR=f"/run/user/{uid}", DISPLAY=":0", WAYLAND_DISPLAY="wayland-0",
                   DBUS_SESSION_BUS_ADDRESS=f"unix:path=/run/user/{uid}/bus", HOME=decky.DECKY_USER_HOME)
        try:
            subprocess.Popen(["/usr/bin/sudo", "-u", decky.DECKY_USER, "--preserve-env", "/usr/bin/xdg-open", CRASH_DIR],
                             env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError as e:
            crashlog.event("warning", f"could not open log folder: {e}")
            return False

    async def log_frontend_error(self, where: str, message: str):
        crashlog.event("error", f"UI error in {where}: {message}")
        return True


def _desktop_session():
    """True when KDE Desktop Mode is running (Gaming Mode has no file manager)."""
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                with open(f"/proc/{pid}/comm") as f:
                    if f.read().strip() in ("plasmashell", "kwin_wayland", "kwin_x11"):
                        return True
            except OSError:
                pass
    return False
