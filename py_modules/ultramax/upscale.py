"""UltraScale: render-resolution upscaler for UltraMax.

How it maps onto a DLSS-style pipeline
--------------------------------------
DLSS (2 through 5) = render fewer pixels -> reconstruct to full res ->
(optionally) generate extra frames -> (DLSS 5) neural re-shading. On the Deck,
without per-game motion vectors or tensor hardware, UltraScale does:

  1. Render fewer pixels      Steam's per-game "Game Resolution" override makes
                              the game render at e.g. 960x600 instead of 1280x800.
  2. Reconstruct to 1280x800  gamescope's FSR 1 (EASU edge-adaptive upscale +
                              RCAS sharpen), fused into the compositor pass it
                              already runs, so no extra frame buffer in the game.
  3. Tune sharpness           Per-preset RCAS strength picked by an offline
                              image-quality sweep (tools/quality_sweep.py) so
                              edges match native sharpness without halos.
  4. Learn per game           Every session's FPS is recorded per preset, and
                              the "Target FPS" preset picks the sharpest
                              resolution that holds your target, the way DLSS's
                              dynamic resolution does, but between launches.

Frame generation (lsfg-vk) and half-rate shading are optional extras, off by
default because they add artifacts (ghosting, latency, blurrier textures).

The frontend talks to Steam (only it can call SteamClient); this module holds
the presets, per-game settings, originals for exact revert, and measurements.
"""

import asyncio
import glob
import json
import os
import time
from collections import deque

from . import gamescope_x11

NATIVE = (1280, 800)

# Resolutions are tried in order; Steam only accepts modes it lists, so each
# preset has 16:9 fallbacks (letterboxed) if the 16:10 mode is refused.
# gs_sharp is gamescope's 0..20 scale (value / 10 = RCAS stops, 0 = sharpest),
# chosen where the sweep's sharpness ratio vs native is closest to 1.0 with the
# lowest halo. steam_sharp is Steam's own 0..5 slider (higher = sharper), used
# as the coarse setting before UltraMax writes the exact gamescope value.
PRESETS = {
    "quality": {
        "label": "Quality",
        "res": ["1152x720", "1280x720"],
        "gs_sharp": 6,
        "steam_sharp": 3,
        "desc": "81% of native pixels. Near-native look.",
    },
    "balanced": {
        "label": "Balanced",
        "res": ["1024x640", "1024x576"],
        "gs_sharp": 4,
        "steam_sharp": 4,
        "desc": "64% of native pixels. Hard to tell from native on the Deck screen.",
    },
    "performance": {
        "label": "Performance (+50% target)",
        "res": ["960x600", "960x540"],
        "gs_sharp": 3,
        "steam_sharp": 4,
        "desc": "56% of native pixels. The +50% FPS preset; slightly softer fine detail.",
    },
    "ultra": {
        "label": "Ultra Performance",
        "res": ["800x500", "854x480", "800x450"],
        "gs_sharp": 1,
        "steam_sharp": 5,
        "desc": "39% of native pixels. Biggest boost, visibly softer.",
    },
}
LADDER = ["quality", "balanced", "performance", "ultra"]  # sharpest -> fastest
MODES = ["off", "target"] + LADDER
MODE_LABELS = {"off": "Off (native)", "target": "Target FPS (learns per game)", **{k: v["label"] for k, v in PRESETS.items()}}
TARGETS = [30, 40, 45, 60, 90]

# GPU-bound FPS model: frame time = fixed + per_pixel * pixels.
# Fixed share (geometry, CPU submission, post at fixed res) is typically
# 15-30 % of a Deck frame; the FSR pass costs ~0.3-0.5 ms at 1280x800.
FIXED_SHARE = (0.15, 0.30)
FSR_MS = 0.4


def pixel_ratio(res):
    w, h = (int(v) for v in res.split("x"))
    return (w * h) / (NATIVE[0] * NATIVE[1])


def estimate_gain(res, base_fps=40.0):
    """(low, high) multiplier on FPS for a fully GPU-bound game. CPU-bound games gain ~0."""
    px = pixel_ratio(res)
    base_ms = 1000.0 / base_fps
    out = []
    for f in FIXED_SHARE[::-1]:
        ms = base_ms * (f + (1 - f) * px) + FSR_MS
        out.append(round(base_ms / ms, 2))
    return tuple(out)


def next_level(level, avg_fps, gpu_busy, target):
    """Target-FPS step between launches (pure, unit-tested).

    level: index in LADDER. Returns (new_level, reason).
    """
    if avg_fps is None:
        return level, "no FPS data yet"
    if avg_fps < target * 0.97 and level < len(LADDER) - 1:
        if gpu_busy is not None and gpu_busy < 80:
            return level, f"{avg_fps:.0f} FPS < {target}, but GPU only {gpu_busy:.0f}% busy (CPU-bound): resolution won't help"
        return level + 1, f"{avg_fps:.0f} FPS < {target}: one step faster"
    if avg_fps >= target * 0.99 and gpu_busy is not None and gpu_busy < 70 and level > 0:
        return level - 1, f"holding {target} with GPU {gpu_busy:.0f}% busy: one step sharper"
    return level, f"{avg_fps:.0f} FPS vs target {target}: staying"


def render_verdict(preset_res, size):
    """Did the lower render resolution really take? (pure, unit-tested)

    size: game_render_size() result. Returns (status, message).
    """
    if not preset_res:
        return "native", ""
    if not size:
        return "unknown", ("Can't read the game's window from gamescope. Tap Run diagnostics and send a screenshot "
                           "of the \"gamescope X11 probe\" line.")
    pw, ph = (int(v) for v in preset_res.split("x"))
    ww, wh = size["window"]
    ow, oh = size.get("output") or (0, 0)
    if ww * wh <= pw * ph * 1.05:
        return "ok", (f"Game renders at {ww}x{wh}. Upscaling is working. If the game's own resolution was already "
                      f"this low, UltraScale has nothing left to cut: use the game's FSR/DLSS-style upscaler if it has one.")
    if ow * oh and ow * oh <= pw * ph * 1.05:
        return "game_ignores", (
            f"Steam gives the game {ow}x{oh}, but it still renders at {ww}x{wh}, so you pay for upscaling "
            f"without the speed-up. In the game's graphics settings set Display mode to Borderless or Windowed "
            f"fullscreen and Resolution to {pw}x{ph} (or the closest 16:10 option), then restart the game."
        )
    return "not_applied", (
        f"The game still renders at {ww}x{wh}. Restart the game so Steam's new resolution takes effect. "
        f"If it stays at {ww}x{wh}, open the game's Properties > General and check that Game Resolution is "
        f"{pw}x{ph} and \"Set resolution for internal and external display\" is on."
    )


def framegen_status():
    """Detect lsfg-vk (Lossless Scaling frame generation Vulkan layer)."""
    home = "/home/deck"
    layers = glob.glob(f"{home}/.local/share/vulkan/implicit_layer.d/*lsfg*") + glob.glob(
        "/usr/share/vulkan/implicit_layer.d/*lsfg*"
    )
    plugin = os.path.isdir(f"{home}/homebrew/plugins/Decky LSFG-VK") or bool(
        glob.glob(f"{home}/homebrew/plugins/*lsfg*")
    )
    dll = bool(glob.glob(f"{home}/.local/share/Steam/steamapps/common/Lossless Scaling/Lossless.dll"))
    return {
        "installed": bool(layers),
        "plugin": plugin,
        "lossless_dll": dll,
        "note": (
            "lsfg-vk is installed. Turn it on per game in the Decky LSFG-VK plugin (2x)."
            if layers
            else "Not installed. Needs Lossless Scaling (paid, on Steam) + the Decky LSFG-VK plugin."
        ),
    }


class UpscaleStore:
    """Per-game upscaler settings, Steam originals and measured FPS."""

    DEFAULTS = {"enabled": False, "default_mode": "performance", "default_target": 60, "games": {}}

    def __init__(self, path):
        self.path = path
        try:
            with open(path) as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}
        for k, v in self.DEFAULTS.items():
            self.data.setdefault(k, v if not isinstance(v, dict) else dict(v))
        self._dirty = False

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.data, f, indent=1)
        os.replace(tmp, self.path)
        self._dirty = False

    def game(self, app_id, name=""):
        g = self.data["games"].setdefault(str(app_id), {})
        g.setdefault("mode", "default")
        g.setdefault("target", None)
        g.setdefault("half_rate", False)
        g.setdefault("level", LADDER.index("balanced"))
        g.setdefault("stats", {})
        if name:
            g["name"] = name
        return g

    def mode_for(self, app_id):
        if not self.data["enabled"] or not app_id:
            return "off"
        m = self.game(app_id)["mode"]
        return self.data["default_mode"] if m == "default" else m

    def preset_for(self, app_id):
        """Concrete LADDER preset id, or None for native."""
        mode = self.mode_for(app_id)
        if mode == "off":
            return None
        if mode == "target":
            return LADDER[self.game(app_id)["level"]]
        return mode

    def target_for(self, app_id):
        return self.game(app_id)["target"] or self.data["default_target"]

    def plan(self, app_id):
        """What the frontend should apply in Steam for this game."""
        if not app_id:
            return {"action": "none"}
        g = self.game(app_id)
        preset = self.preset_for(app_id)
        if preset is None:
            if g.get("originals"):
                return {"action": "restore", "originals": g["originals"]}
            return {"action": "none"}
        p = PRESETS[preset]
        return {
            "action": "apply",
            "preset": preset,
            "res": p["res"],
            "steam_sharp": p["steam_sharp"],
            "gs_sharp": p["gs_sharp"],
            "half_rate": bool(g["half_rate"]),
            "have_originals": bool(g.get("originals")),
        }

    def record_applied(self, app_id, report):
        g = self.game(app_id)
        if report.get("originals") and not g.get("originals"):
            g["originals"] = report["originals"]  # first touch only: true Steam originals
        o = g.get("originals")
        if o is not None and "internalOverride" not in o and isinstance(report.get("internal_original"), bool):
            o["internalOverride"] = report["internal_original"]
        if report.get("restored"):
            g.pop("originals", None)
            g["applied_res"] = None
        else:
            g["applied_res"] = report.get("res")
        g["apply_error"] = report.get("error") or ""
        self.save()

    # ------------------------------------------------ measurements

    def add_sample(self, app_id, key, fps, low1, gpu, vram_mb):
        st = self.game(app_id)["stats"].setdefault(
            key, {"n": 0, "fps": 0.0, "low1": 0.0, "gpu": 0.0, "vram": 0.0, "sessions": 0}
        )
        n = st["n"]
        for k, v in (("fps", fps), ("low1", low1), ("gpu", gpu), ("vram", vram_mb)):
            if v is not None:
                st[k] = (st[k] * n + v) / (n + 1)
        st["n"] = n + 1
        self._dirty = True

    def reset_stats(self, app_id):
        g = self.game(app_id)
        g["stats"] = {}
        g.pop("last_auto", None)
        self.save()

    def measured(self, app_id):
        stats = self.game(app_id)["stats"]
        base = stats.get("native")
        out = []
        for key in ["native"] + LADDER:
            s = stats.get(key)
            if not s or s["n"] < 30:
                continue
            gain = round(s["fps"] / base["fps"], 2) if base and base["n"] >= 30 and base["fps"] else None
            out.append({
                "key": key,
                "label": "Native" if key == "native" else PRESETS[key]["label"],
                "fps": round(s["fps"], 1),
                "low1": round(s["low1"], 1),
                "gpu": round(s["gpu"]),
                "vram_mb": round(s["vram"]),
                "minutes": round(s["n"] / 60, 1),
                "gain": gain,
            })
        return out


def effect_verdict(measured, preset):
    """Is UltraScale actually helping this game? (pure, unit-tested)

    Needs >= 3 min of both native and the active preset. Returns (status, msg)
    with status one of: none (not enough data), helps, no_effect, slower.
    """
    rows = {m["key"]: m for m in measured}
    nat, cur = rows.get("native"), rows.get(preset or "")
    if not preset or not nat or not cur or nat["minutes"] < 3 or cur["minutes"] < 3 or not nat["fps"]:
        return "none", ""
    gain = cur["fps"] / nat["fps"]
    if gain >= 1.05:
        return "helps", f"Measured: {pct(gain)} vs native ({cur['fps']:.0f} vs {nat['fps']:.0f} FPS)."
    tip = ("UltraScale isn't adding anything in this game. Usually the game is already at a low resolution in its "
           "own settings, or it's CPU-bound. If the game has its own upscaler (FSR 2/3, XeSS, DLSS), use that at "
           "1280x800 output and set this game to Off here. It uses the game's motion data and looks and runs better.")
    if gain < 0.97:
        return "slower", f"Measured {pct(gain)}: slower than native ({cur['fps']:.0f} vs {nat['fps']:.0f} FPS). " + tip
    return "no_effect", f"Measured {pct(gain)} vs native ({cur['fps']:.0f} vs {nat['fps']:.0f} FPS). " + tip


def pct(x):
    return f"{'+' if x >= 1 else ''}{round((x - 1) * 100)}%"


class SessionRecorder:
    """Samples FPS / GPU / VRAM once a second while a game runs and the
    upscaler feature is on, keyed by the preset that is active, and runs the
    Target-FPS step when the game exits."""

    def __init__(self, store, fps, metrics, get_app, logger=None):
        self.store, self.fps, self.metrics, self.get_app, self.log = store, fps, metrics, get_app, logger
        self.task = None
        self.session = None  # {"app":, "key":, "fps": [], "gpu": []}
        self.last_note = ""
        # exact-sharpness keeper: the gamescope value we want, and the value
        # Steam wrote from its coarse slider. If Steam re-writes its own value
        # (focus change, overlay) we put ours back; if the live value is
        # anything else the user moved Steam's slider, and we leave it alone.
        self.sharp_want = None
        self.sharp_steam = None
        self.sharp_user_override = False

    def keep_sharpness(self, want, steam_value):
        self.sharp_want, self.sharp_steam, self.sharp_user_override = want, steam_value, False

    def _check_sharpness(self):
        if self.sharp_want is None:
            return
        live = live_scaler()
        if not live or live.get("filter") != "fsr" or live.get("sharpness") is None:
            return
        if live["sharpness"] == self.sharp_want:
            return
        if self.sharp_steam is None or live["sharpness"] == self.sharp_steam:
            apply_exact_sharpness(self.sharp_want)
        else:
            self.sharp_user_override = True
            self.sharp_want = None

    def start(self):
        if not self.task or self.task.done():
            self.task = asyncio.get_event_loop().create_task(self._loop())

    async def stop(self):
        self._end_session()
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
            self.task = None

    def _end_session(self):
        s, self.session = self.session, None
        if self.store._dirty:
            self.store.save()
        if not s or len(s["fps"]) < 120:
            return
        app = s["app"]
        if self.store.mode_for(app) != "target" or s["key"] == "native":
            return
        g = self.store.game(app)
        fps = sorted(s["fps"])[len(s["fps"]) // 2]  # median: robust to loading screens
        gpu = sum(s["gpu"]) / len(s["gpu"]) if s["gpu"] else None
        new, why = next_level(g["level"], fps, gpu, self.store.target_for(app))
        g["level"] = new
        g["last_auto"] = why
        self.last_note = why
        self.store.save()
        if self.log:
            self.log.info(f"upscale target: app {app}: {why}")

    async def _loop(self):
        try:
            while True:
                await asyncio.sleep(1.0)
                app = self.get_app()
                # Native baseline: also recorded with the upscaler switched off,
                # but only for games that have UltraScale history to compare.
                has_history = bool(app) and str(app) in self.store.data["games"] and any(
                    k != "native" for k in self.store.game(app)["stats"])
                if not app or not (self.store.data["enabled"] or has_history):
                    self._end_session()
                    continue
                preset = self.store.preset_for(app)
                key = preset or "native"
                if preset is None:
                    self.sharp_want = None
                elif int(time.monotonic()) % 5 == 0:
                    self._check_sharpness()
                if not self.session or self.session["app"] != app or self.session["key"] != key:
                    self._end_session()
                    # last 30 min only: bounded memory on long sessions
                    self.session = {"app": app, "key": key, "fps": deque(maxlen=1800), "gpu": deque(maxlen=1800),
                                    "t0": time.monotonic()}
                self.fps.touch(app)
                if time.monotonic() - self.session["t0"] < 20:
                    continue  # skip shader compile / loading right after launch or a change
                st = self.fps.stats()
                if not st.get("fps"):
                    continue
                m = self.metrics.read()
                self.store.add_sample(app, key, st["fps"], st.get("fps_low1"), m.get("gpu_load"), m.get("vram_used_mb"))
                self.session["fps"].append(st["fps"])
                if m.get("gpu_load") is not None:
                    self.session["gpu"].append(m["gpu_load"])
                if len(self.session["fps"]) % 60 == 0:
                    self.store.save()
        except asyncio.CancelledError:
            raise


def apply_exact_sharpness(gs_value):
    """Write the preset's exact gamescope sharpness after Steam applied FSR."""
    return gamescope_x11.write_sharpness(gs_value)


def live_scaler():
    try:
        return gamescope_x11.read_scaler()
    except Exception:  # noqa: BLE001
        return None
