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
from ultramax.updater import UpdateError, Updater, schedule_decky_restart
from ultramax.tuning import PRESET_LABELS, PRESETS, Tuner
from ultramax import framegen, upscale

SETTINGS = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
STATE = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "state.json")
HEARTBEAT = os.path.join(decky.DECKY_PLUGIN_RUNTIME_DIR, "heartbeat")
LOCKOUT = os.path.join(decky.DECKY_PLUGIN_RUNTIME_DIR, "lockout.json")
GUARDIAN = os.path.join(decky.DECKY_PLUGIN_DIR, "py_modules", "ultramax", "guardian.py")
CRASH_DIR = os.path.join(decky.DECKY_PLUGIN_LOG_DIR, "crash")
CLEAN_ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}  # no PyInstaller LD_LIBRARY_PATH
UPSCALE = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "upscale.json")

DEFAULTS = {
    "enabled": False,       # master switch, off until the user turns it on
    "default_mode": "auto",  # preset used for games without their own profile
    "profiles": {},         # appid -> {"mode": preset|"default", "name": str}
    "boot": {"pending": False, "strikes": 0},  # crash-loop guard
}

# After this many startups in a row where the Steam UI went down before
# UltraMax's frontend finished loading, it starts in safe mode (no direct
# Steam client calls). Decky itself shuts down after ~4 rapid UI crashes,
# so this kicks in first.
SAFE_MODE_STRIKES = 2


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
        self.updater = Updater(decky.DECKY_PLUGIN_DIR, decky.DECKY_PLUGIN_SETTINGS_DIR, decky.DECKY_PLUGIN_RUNTIME_DIR,
                               getattr(decky, "DECKY_PLUGIN_VERSION", None) or _local_version(), decky.logger)
        self.tuner = Tuner(STATE)
        self.metrics = Metrics()
        self.fps = FpsMonitor(decky.logger)
        self.app_id = 0
        self.app_name = ""
        self.ui_app_id = 0        # what the Steam UI reported
        self.gs_app_id = 0        # what gamescope says is focused
        self.app_source = "none"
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
        self.upscale = upscale.UpscaleStore(UPSCALE)
        self.recorder = upscale.SessionRecorder(self.upscale, self.fps, self.metrics, lambda: self.app_id, decky.logger)
        self.recorder.start()
        # Start stock until the frontend reports which game (if any) is running.
        await self._apply()
        decky.logger.info("UltraMax loaded")

    async def _unload(self):
        # Leave the Deck at stock whenever the plugin isn't running.
        self.safety_task.cancel()
        await self.auto.stop()
        await self.recorder.stop()
        self.tuner.revert_all()
        self._stop_guardian()
        decky.logger.info("UltraMax unloaded, tweaks reverted")

    async def _uninstall(self):
        Tuner(STATE).revert_all()
        try:
            framegen.remove_profiles()
        except OSError:
            pass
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
                if n % 3 == 0:
                    fa = await asyncio.get_event_loop().run_in_executor(None, self._poll_gamescope_app)
                    if fa is not None and fa != 769:  # 769 = Steam's own UI/overlay: keep the last game
                        self._gs_ui_since = None
                        if fa != self.gs_app_id:
                            self.gs_app_id = fa
                            await self._resolve_app()
                    elif fa == 769 and self.gs_app_id:
                        # Steam UI focused for 30 s straight: the game has most likely exited.
                        self._gs_ui_since = getattr(self, "_gs_ui_since", None) or now
                        if now - self._gs_ui_since >= 30:
                            self.gs_app_id, self._gs_ui_since = 0, None
                            await self._resolve_app()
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
            "version": _local_version() or self.updater.current,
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
        new = int(app_id or 0)
        if self.ui_app_id and not new:
            self.gs_app_id = 0  # the UI saw the game exit; drop any stale gamescope id
        self.ui_app_id = new
        if self.ui_app_id:
            self.app_name = name or self.app_name
        await self._resolve_app()
        return True

    async def _resolve_app(self):
        """Game detection from two sources: the Steam UI (preferred) and
        gamescope's focused app (fallback when the UI reports nothing)."""
        if self.ui_app_id:
            app, src = self.ui_app_id, "Steam UI"
        elif self.gs_app_id:
            app, src = self.gs_app_id, "gamescope"
        else:
            app, src = 0, "none"
        if app != self.app_id:
            self.app_id, self.app_source = app, src
            if not app:
                self.app_name = ""
            decky.logger.info(f"running app -> {app} ({src}) {self.app_name}")
            await self._apply()
        else:
            self.app_source = src

    def _poll_gamescope_app(self):
        try:
            from ultramax.gamescope_x11 import read_scaler
            r = read_scaler()
        except Exception:  # noqa: BLE001
            return None
        if not r:
            return None
        fa = r.get("focused_app") or 0
        return fa

    @crashlog.guarded("revert_now")
    async def revert_now(self):
        self.settings["enabled"] = False
        self._save()
        self.upscale.data["enabled"] = False  # frontend then restores Steam's per-game settings
        self.upscale.save()
        for g in self.upscale.data["games"].values():
            g.get("fg", {}).pop("enabled", None)
        try:
            framegen.remove_profiles()
        except OSError:
            pass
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

    # ------------------------------------------------------------ diagnostics

    async def get_diagnostics(self, safe_mode: bool = False):
        from ultramax.tuning import _read, find_gpu_device, is_supported_device
        rows = []

        def add(label, ok, detail):
            rows.append({"label": label, "ok": ok, "detail": detail})

        board = _read("/sys/class/dmi/id/board_name") or "?"
        add("Steam Deck detected", is_supported_device(), f"board {board} ({'OLED' if board == 'Galileo' else 'LCD' if board == 'Jupiter' else 'unknown'})")
        add("UltraMax switched on", self.settings["enabled"], "" if self.settings["enabled"] else "turn on the UltraMax switch")
        add("Game detected", bool(self.app_id),
            f"app {self.app_id} via {self.app_source}" if self.app_id else "no running game seen; tuning only applies while a game runs")
        prof = self.settings["profiles"].get(str(self.app_id), {}).get("mode", "default")
        wanted = self.settings["default_mode"] if prof == "default" else prof
        why = []
        if self.guard.level != "ok":
            why.append(f"thermal guard: {self.guard.reason}")
        if not getattr(self, "guardian_ok", False):
            why.append("safety guardian not running, so only Smooth is allowed")
        if safe_mode:
            why.append("safe mode (upscaler and Steam hooks paused)")
        add("Mode", self.active_mode == wanted or not self.app_id or not self.settings["enabled"],
            f"wanted {wanted}, active {self.active_mode}" + (f" ({'; '.join(why)})" if why else ""))
        add("Safety guardian running", bool(getattr(self, "guardian_ok", False)), "journalctl -u ultramax-guardian for details")
        add("Thermal guard", self.guard.level == "ok", self.guard.reason or "ok")

        applied = self.tuner.applied()
        add("Tweaks applied now", bool(applied), ", ".join(applied) if applied else "none (Deck is at stock)")
        if self.last_errors:
            add("Tweak errors", False, "; ".join(self.last_errors))

        # live read-back of what the kernel actually has
        pol = "/sys/devices/system/cpu/cpufreq/policy0"
        gov, maxf = _read(f"{pol}/scaling_governor"), _read(f"{pol}/scaling_max_freq")
        add("CPU governor / max clock", None, f"{gov} / {int(maxf) // 1000 if maxf and maxf.isdigit() else '?'} MHz")
        g = find_gpu_device()
        if g:
            lvl = _read(os.path.join(g, "power_dpm_force_performance_level"))
            cur = [l for l in (_read(os.path.join(g, "pp_dpm_sclk")) or "").splitlines() if l.strip().endswith("*")]
            add("GPU clock mode", None, f"{lvl}" + (f", now {cur[0].split(':', 1)[1].replace('*', '').strip()}" if cur else ""))
        else:
            add("GPU found", False, "amdgpu device not found")
        add("Memory tuning", None, f"swappiness {_read('/proc/sys/vm/swappiness')}, THP {_read('/sys/kernel/mm/transparent_hugepage/enabled')}")

        # is the game simply capped?
        m = self.metrics.read()
        fs = self.fps.stats() if self.app_id else {}
        fps, gpu = fs.get("fps"), m.get("gpu_load")
        if self.app_id and fs.get("fps_available") is False:
            add("FPS counter", False, fs.get("fps_error") or "unavailable")
        if fps:
            cap = next((c for c in (90, 60, 45, 40, 30) if abs(fps - c) <= c * 0.03), None)
            if cap and (gpu is None or gpu < 85):
                add("Frame limit", False, f"game sits at {fps:.0f} FPS with the GPU only {gpu:.0f}% busy: it's capped (Steam frame limit, "
                    f"refresh rate or in-game V-sync). Tuning can't go past a cap; raise or turn off the limit to see gains.")
            elif gpu is not None and gpu >= 90:
                add("Bottleneck", None, f"GPU-bound ({gpu:.0f}% busy at {fps:.0f} FPS): Auto shifts power to the GPU, gains are usually a few %")
            else:
                add("Bottleneck", None, f"{fps:.0f} FPS, GPU {gpu if gpu is not None else '?'}% busy")
        apu_w, tdp = m.get("apu_watts"), m.get("tdp_slow_w")
        if gpu is not None and gpu >= 95 and apu_w and tdp and apu_w >= tdp * 0.9:
            add("Power limit", False, f"GPU {gpu:.0f}% busy at {apu_w:.1f} of {tdp:.0f} W: the APU is at its stock power limit. "
                "Clock/power tuning is maxed out here; only rendering fewer pixels (upscaler, lower in-game resolution "
                "or settings) raises FPS further. A 30 FPS limit gives the smoothest frame pacing at this load.")
        vu, vt = m.get("vram_used_mb"), m.get("vram_total_mb")
        if vu and vt and vu >= vt * 0.95:
            add("VRAM", False, f"{vu / 1024:.1f} of {vt / 1024:.1f} GB used: the game is spilling into shared RAM, which can cause "
                "stutter. Lower texture quality in-game. (Optional: the Deck BIOS 'UMA Frame Buffer Size' setting can "
                "reserve 4 GB; it's a stock option, but changes RAM left for the system.)")
        try:
            from ultramax.gamescope_x11 import read_scaler
            sc = read_scaler()
        except Exception:  # noqa: BLE001
            sc = None
        add("Live scaler readable", bool(sc), f"filter {sc.get('filter')}, sharpness {sc.get('sharpness')}" if sc
            else "couldn't read gamescope's scaler; the upscaler can't confirm FSR is active")
        if self.app_id and self.upscale.preset_for(self.app_id):
            rc = self._render_check(self.app_id, self.upscale.preset_for(self.app_id))
            add("Upscaler render size", rc["status"] == "ok" if rc["status"] != "unknown" else None, rc["message"])
        if not sc or (self.app_id and self.upscale.preset_for(self.app_id)):
            try:
                from ultramax.gamescope_x11 import probe
                lines = probe()
            except Exception as e:  # noqa: BLE001
                lines = [f"probe failed: {e}"]
            add("gamescope X11 probe", None, " · ".join(lines))
        try:
            fgst = framegen.status()
            add("Frame generation (lsfg-vk)", fgst["ready"] or None,
                f"layer: {fgst['layer'] or 'not found'} · Lossless Scaling: {fgst['dll'] or 'not found'} · "
                f"Decky plugin: {fgst['decky_plugin'] or 'none'} · config: {fgst['conf'] or 'none'} · "
                f"checked: {', '.join(fgst['checked'])}")
        except Exception as e:  # noqa: BLE001
            add("Frame generation (lsfg-vk)", None, f"check failed: {e}")
        a = self.auto.status() if self.active_mode == "auto" else None
        if a:
            add("Auto controller", None, f"{a['bound']}, CPU cap {a['cpu_cap_mhz']} MHz, GPU pinned {a['gpu_pinned']}: {a['last_action']}")
        crashlog.event("info", "diagnostics: " + " | ".join(f"{r['label']}={r['detail']}" for r in rows))
        return rows

    # ------------------------------------------------------------ updates

    async def check_update(self, force: bool = False):
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.updater.check, bool(force))

    async def _restart_after(self, label):
        # Put the Deck at stock before Decky restarts (the new version re-applies).
        await self.auto.stop()
        self.tuner.revert_all()
        schedule_decky_restart(3)
        crashlog.event("info", f"{label}; restarting Decky in 3 s")

    async def install_update(self):
        loop = asyncio.get_event_loop()
        try:
            version = await loop.run_in_executor(None, self.updater.install_latest)
            await self._restart_after(f"updated to {version}")
            return {"ok": True, "version": version}
        except UpdateError as e:
            crashlog.event("warning", f"update failed: {e}")
            return {"ok": False, "error": str(e)}
        except Exception as e:  # noqa: BLE001
            crashlog.crash("install_update")
            return {"ok": False, "error": f"update failed: {e}"}

    async def rollback_update(self):
        try:
            version = self.updater.rollback()
            await self._restart_after(f"rolled back to {version}")
            return {"ok": True, "version": version}
        except Exception as e:  # noqa: BLE001
            crashlog.event("warning", f"roll back failed: {e}")
            return {"ok": False, "error": str(e)}

    async def frontend_boot_begin(self):
        """Called by the UI as it starts. A previous start that never reported
        'ok' means the Steam UI died while we were loading."""
        b = self.settings.setdefault("boot", {"pending": False, "strikes": 0})
        if b.get("pending"):
            b["strikes"] = int(b.get("strikes", 0)) + 1
            crashlog.event("error", f"Steam UI restarted while UltraMax was loading (unclean start #{b['strikes']})")
        b["pending"] = True
        self._save()
        safe = b["strikes"] >= SAFE_MODE_STRIKES
        if safe:
            crashlog.event("warning", "starting in SAFE MODE: Steam integrations (upscaler, game tracking hooks) paused")
        return {"safe_mode": safe, "strikes": b["strikes"]}

    async def frontend_boot_ok(self, safe_mode: bool):
        b = self.settings.setdefault("boot", {"pending": False, "strikes": 0})
        b["pending"] = False
        if not safe_mode:
            b["strikes"] = 0  # a clean, full start clears the record
        self._save()
        return True

    async def exit_safe_mode(self):
        self.settings["boot"] = {"pending": False, "strikes": 0}
        self._save()
        crashlog.event("info", "safe mode turned off from the UI")
        return True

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


    # ------------------------------------------------------------ upscaler API
    # Steam settings (game resolution, scaling filter, half-rate shading) can
    # only be changed from the frontend through SteamClient, so the backend
    # hands out a plan, the frontend applies it and reports back.

    @crashlog.guarded("get_upscaler")
    async def get_upscaler(self):
        up = self.upscale
        app = self.app_id
        g = up.game(app, self.app_name) if app else None
        preset = up.preset_for(app) if app else None
        return {
            "enabled": up.data["enabled"],
            "default_mode": up.data["default_mode"],
            "default_target": up.data["default_target"],
            "modes": [{"id": k, "label": upscale.MODE_LABELS[k]} for k in upscale.MODES],
            "targets": upscale.TARGETS,
            "presets": {
                k: {**v, "pixels": round(upscale.pixel_ratio(v["res"][0]), 2), "est": upscale.estimate_gain(v["res"][0])}
                for k, v in upscale.PRESETS.items()
            },
            "app_id": app,
            "game": None if not g else {
                "mode": g["mode"],
                "target": g["target"],
                "half_rate": g["half_rate"],
                "active_mode": up.mode_for(app),
                "preset": preset,
                "applied_res": g.get("applied_res"),
                "apply_error": g.get("apply_error", ""),
                "last_auto": g.get("last_auto", ""),
                "measured": up.measured(app),
                "effect": dict(zip(("status", "message"), upscale.effect_verdict(up.measured(app), preset))),
            },
            "live": upscale.live_scaler(),
            "render": self._render_check(app, preset),
            "sharp_user_override": self.recorder.sharp_user_override,
            "framegen": upscale.framegen_status(),
        }

    def _render_check(self, app, preset):
        if not app:
            return None
        size = None
        try:
            from ultramax.gamescope_x11 import game_render_size
            size = game_render_size(app)
        except Exception:  # noqa: BLE001
            size = None
        res = None
        if preset:
            g = self.upscale.game(app)
            res = g.get("applied_res") or upscale.PRESETS[preset]["res"][0]
        status, msg = upscale.render_verdict(res, size)
        return {
            "status": status,
            "message": msg,
            "window": "x".join(map(str, size["window"])) if size else None,
            "output": "x".join(map(str, size["output"])) if size and size.get("output") else None,
        }

    # ------------------------------------------------------------ frame generation (lsfg-vk)

    def _fg_games(self):
        return {a: g["fg"] for a, g in self.upscale.data["games"].items()
                if g.get("fg", {}).get("enabled") and g["fg"].get("exe")}

    @crashlog.guarded("get_framegen")
    async def get_framegen(self):
        st = framegen.status()
        app = self.app_id
        g = self.upscale.game(app, self.app_name).setdefault("fg", {}) if app else None
        if g is not None and not g.get("exe"):
            exe = framegen.find_game_exe(app)
            if exe:
                g["exe"] = exe
        return {
            **st,
            "app_id": app,
            "game": None if g is None else {
                "enabled": bool(g.get("enabled")),
                "exe": g.get("exe"),
                "multiplier": g.get("multiplier", 2),
                "flow_scale": g.get("flow_scale", 0.8),
                "performance_mode": g.get("performance_mode", True),
            },
            "multipliers": framegen.MULTIPLIERS,
            "flow_scales": framegen.FLOW_SCALES,
            "error": getattr(self, "_fg_error", ""),
        }

    @crashlog.guarded("set_framegen_game")
    async def set_framegen_game(self, enabled: bool, multiplier: int, flow_scale: float, performance_mode: bool):
        self._fg_error = ""
        if self.app_id:
            g = self.upscale.game(self.app_id, self.app_name).setdefault("fg", {})
            if not g.get("exe"):
                g["exe"] = framegen.find_game_exe(self.app_id)
            g["enabled"] = bool(enabled)
            if int(multiplier or 0) in framegen.MULTIPLIERS:
                g["multiplier"] = int(multiplier)
            if flow_scale and 0.25 <= float(flow_scale) <= 1.0:
                g["flow_scale"] = round(float(flow_scale), 2)
            g["performance_mode"] = bool(performance_mode)
            g["name"] = self.app_name
            self.upscale.save()
            if g["enabled"] and not g.get("exe"):
                self._fg_error = "Couldn't find this game's executable. Start the game, then try again."
            else:
                try:
                    ok, msg = framegen.write_profiles(self._fg_games())
                    if not ok:
                        self._fg_error = msg
                except OSError as e:
                    self._fg_error = f"Couldn't write the lsfg-vk config: {e}"
        return await self.get_framegen()

    @crashlog.guarded("reset_upscaler_stats")
    async def reset_upscaler_stats(self):
        if self.app_id:
            self.upscale.reset_stats(self.app_id)
        return await self.get_upscaler()

    @crashlog.guarded("set_upscaler_enabled")
    async def set_upscaler_enabled(self, enabled: bool):
        self.upscale.data["enabled"] = bool(enabled)
        self.upscale.save()
        return await self.get_upscaler()

    @crashlog.guarded("set_upscaler_default")
    async def set_upscaler_default(self, mode: str, target: int):
        if mode in upscale.MODES and mode != "off":
            self.upscale.data["default_mode"] = mode
        if int(target or 0) in upscale.TARGETS:
            self.upscale.data["default_target"] = int(target)
        self.upscale.save()
        return await self.get_upscaler()

    @crashlog.guarded("set_upscaler_game")
    async def set_upscaler_game(self, mode: str, target: int, half_rate: bool):
        if self.app_id:
            g = self.upscale.game(self.app_id, self.app_name)
            if mode in upscale.MODES or mode == "default":
                g["mode"] = mode
            g["target"] = int(target) if int(target or 0) in upscale.TARGETS else None
            g["half_rate"] = bool(half_rate)
            self.upscale.save()
        return await self.get_upscaler()

    @crashlog.guarded("upscaler_restore_list")
    async def upscaler_restore_list(self):
        """Games whose Steam settings UltraMax changed and should now put back."""
        return [int(a) for a, g in self.upscale.data["games"].items()
                if g.get("originals") and self.upscale.plan(int(a)).get("action") == "restore"]

    @crashlog.guarded("upscaler_plan")
    async def upscaler_plan(self, app_id: int):
        return self.upscale.plan(int(app_id or 0))

    @crashlog.guarded("upscaler_applied")
    async def upscaler_applied(self, app_id: int, report: dict):
        app_id = int(app_id or 0)
        if not app_id:
            return False
        self.upscale.record_applied(app_id, report or {})
        plan = self.upscale.plan(app_id)
        if app_id != self.app_id:
            return True  # game not running: nothing live to refine
        if plan.get("action") == "apply" and not report.get("error"):
            # Let Steam push its coarse sharpness to gamescope, then refine it.
            await asyncio.sleep(1.0)
            live = upscale.live_scaler() or {}
            steam_val = live.get("sharpness")
            if upscale.apply_exact_sharpness(plan["gs_sharp"]):
                self.recorder.keep_sharpness(plan["gs_sharp"], steam_val)
        else:
            self.recorder.keep_sharpness(None, None)
        return True


def _local_version():
    try:
        with open(os.path.join(decky.DECKY_PLUGIN_DIR, "package.json")) as f:
            return json.load(f).get("version")
    except (OSError, ValueError):
        return None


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
