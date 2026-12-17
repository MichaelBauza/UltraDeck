import json
import os

import decky  # provided by Decky Loader

from ultramax.adaptive import AutoController
from ultramax.gamescope_fps import FpsMonitor
from ultramax.metrics import Metrics
from ultramax.tuning import PRESET_LABELS, PRESETS, Tuner

SETTINGS = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
STATE = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "state.json")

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
        self.settings = _load_settings()
        self.tuner = Tuner(STATE)
        self.metrics = Metrics()
        self.fps = FpsMonitor(decky.logger)
        self.app_id = 0
        self.app_name = ""
        self.last_errors = []
        self.active_mode = "off"
        self.auto = AutoController(self.tuner, self.fps, lambda: self.app_id, decky.logger)
        # Start stock until the frontend reports which game (if any) is running.
        await self._apply()
        decky.logger.info("UltraMax loaded")

    async def _unload(self):
        # Leave the Deck at stock whenever the plugin isn't running.
        await self.auto.stop()
        self.tuner.revert_all()
        decky.logger.info("UltraMax unloaded, tweaks reverted")

    async def _uninstall(self):
        Tuner(STATE).revert_all()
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
        return self.settings["default_mode"] if mode == "default" else mode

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
        }

    async def set_enabled(self, enabled: bool):
        self.settings["enabled"] = bool(enabled)
        self._save()
        await self._apply()
        return await self.get_state()

    async def set_default_mode(self, mode: str):
        if mode in PRESETS:
            self.settings["default_mode"] = mode
            self._save()
            await self._apply()
        return await self.get_state()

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

    async def set_running_app(self, app_id: int, name: str):
        app_id = int(app_id or 0)
        if app_id != self.app_id:
            self.app_id, self.app_name = app_id, name or ""
            decky.logger.info(f"running app -> {app_id} {name}")
            await self._apply()
        return True

    async def revert_now(self):
        self.settings["enabled"] = False
        self._save()
        await self._apply()
        return await self.get_state()

    async def get_metrics(self):
        if self.app_id:
            self.fps.touch(self.app_id)
        m = self.metrics.read()
        m.update(self.fps.stats() if self.app_id else {"fps": None, "fps_low1": None, "frametime_ms": None,
                                                       "fps_available": None, "fps_error": ""})
        m["active_mode"] = self.active_mode
        m["auto"] = self.auto.status() if self.active_mode == "auto" else None
        return m
