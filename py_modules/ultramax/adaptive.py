"""Auto mode: a live controller that splits the Deck's fixed power budget
between CPU and GPU based on what the running game is actually limited by.

Why this works
--------------
The Deck OLED's APU shares one ~15 W budget between CPU and GPU. When a game
is GPU-bound, CPU cores clocking high (often just spinning in driver/wait
loops) burn watts the GPU could have used. Capping the CPU's max clock hands
that power to the GPU, which then clocks higher -> more FPS. When the game is
CPU-bound the opposite is true: lift the CPU cap and let the GPU float.

Nothing here exceeds stock: the CPU cap only ever goes *down* from the stock
maximum, and the GPU pin uses the driver's own stock maximum.

The loop
--------
Every 0.25 s: sample GPU busy %, per-core CPU load.
Every 2 s (one "window"): classify and maybe act.

  * GPU-bound  : GPU busy >= 90 %
  * CPU-bound  : busiest core >= 90 % and GPU busy < 85 %
  * Headroom   : neither (frame-capped, menus, light games)

  Action table
    CPU-bound              -> raise CPU cap 2 steps, release GPU pin
    busiest core > 85 %    -> raise CPU cap 1 step
    busiest core < 75 %    -> *try* lowering the CPU cap 1 step (an experiment)
    GPU-bound (2 windows)  -> pin GPU at stock max

  Every experiment (cap lowered) is verified: two windows later, if FPS
  dropped more than 3 % against the pre-change baseline, the change is undone
  and experiments pause for 30 s. That hill-climb finds the lowest CPU clock
  that costs no FPS for *this* game scene, and keeps re-checking as the scene
  changes. Without an FPS reading it never goes below a safe 2.0 GHz.
"""

import asyncio
import glob
import os
import time

from . import crashlog
from .tuning import CpuCapTweak, _read, find_gpu_device

STEP_KHZ = 200_000
FLOOR_KHZ = 1_400_000          # never cap below this
FLOOR_NO_FPS_KHZ = 2_000_000   # floor when FPS feedback is unavailable
SAMPLE_S = 0.25
WINDOW_S = 2.0
SETTLE_WINDOWS = 2
FPS_DROP_TOLERANCE = 0.03
COOLDOWN_S = 30.0


class Policy:
    """Pure decision logic (no I/O) so it can be unit-tested."""

    def __init__(self, lo_khz, hi_khz):
        self.hi = hi_khz
        self.floor = max(lo_khz or 0, FLOOR_KHZ)
        self.cap = hi_khz
        self.gpu_pin = False
        self.gpu_bound_streak = 0
        self.pending = None  # (old_cap, baseline_fps, windows_waited)
        self.cooldown_until = 0.0
        self.label = "Measuring"
        self.last_action = "Started"

    def decide(self, gpu_busy, core_max, fps, now):
        """Returns (cap_khz, gpu_pin) to apply."""
        gpu_bound = gpu_busy >= 90
        cpu_bound = core_max >= 90 and gpu_busy < 85
        self.label = "GPU-bound" if gpu_bound else "CPU-bound" if cpu_bound else "Headroom"
        self.gpu_bound_streak = self.gpu_bound_streak + 1 if gpu_bound else 0

        # GPU pin: on after sustained GPU-bound, off when CPU needs the budget.
        if self.gpu_bound_streak >= 2:
            self.gpu_pin = True
        elif cpu_bound:
            self.gpu_pin = False

        # Verify the last experiment before trying anything else.
        if self.pending:
            old_cap, baseline, waited = self.pending
            waited += 1
            if cpu_bound:  # cap is clearly hurting: undo immediately
                self.cap = old_cap
                self.pending = None
                self.cooldown_until = now + COOLDOWN_S
                self.last_action = f"CPU saturated, restored {old_cap // 1000} MHz"
                return self.cap, self.gpu_pin
            if waited < SETTLE_WINDOWS:
                self.pending = (old_cap, baseline, waited)
                return self.cap, self.gpu_pin
            self.pending = None
            if baseline and fps is not None and fps < baseline * (1 - FPS_DROP_TOLERANCE):
                self.cap = old_cap
                self.cooldown_until = now + COOLDOWN_S
                self.last_action = f"FPS fell {baseline:.0f}->{fps:.0f}, restored {old_cap // 1000} MHz"
                return self.cap, self.gpu_pin
            self.last_action = f"Kept {self.cap // 1000} MHz (FPS held)"

        floor = self.floor if fps is not None else max(self.floor, FLOOR_NO_FPS_KHZ)
        if cpu_bound and self.cap < self.hi:
            self.cap = min(self.hi, self.cap + 2 * STEP_KHZ)
            self.last_action = f"CPU-bound, raised cap to {self.cap // 1000} MHz"
        elif core_max > 85 and self.cap < self.hi:
            self.cap = min(self.hi, self.cap + STEP_KHZ)
            self.last_action = f"CPU busy, raised cap to {self.cap // 1000} MHz"
        elif core_max < 75 and self.cap > floor and now >= self.cooldown_until:
            old = self.cap
            self.cap = max(floor, self.cap - STEP_KHZ)
            self.pending = (old, fps, 0)
            self.last_action = f"Trying CPU cap {self.cap // 1000} MHz"
        elif self.cap < floor:
            self.cap = floor
        return self.cap, self.gpu_pin


class _Sampler:
    def __init__(self):
        self.gpu = find_gpu_device()
        self.prev = None

    def core_loads(self):
        rows = {}
        for line in (_read("/proc/stat") or "").splitlines():
            if line.startswith("cpu") and line[3:4].isdigit():
                parts = line.split()
                vals = [int(x) for x in parts[1:]]
                rows[parts[0]] = (sum(vals), vals[3] + (vals[4] if len(vals) > 4 else 0))
        out = []
        if self.prev:
            for k, (tot, idle) in rows.items():
                if k in self.prev:
                    dt, di = tot - self.prev[k][0], idle - self.prev[k][1]
                    if dt > 0:
                        out.append(100.0 * (dt - di) / dt)
        self.prev = rows
        return out

    def gpu_busy(self):
        v = _read(os.path.join(self.gpu, "gpu_busy_percent")) if self.gpu else None
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0


class AutoController:
    def __init__(self, tuner, fps_monitor, get_app_id, logger=None):
        self.tuner = tuner
        self.fps = fps_monitor
        self.get_app_id = get_app_id
        self.log = logger
        self.task = None
        self.policy = None
        self.app_id = None

    def running(self):
        return self.task is not None and not self.task.done()

    def start(self):
        if not self.running():
            self.task = asyncio.get_event_loop().create_task(self._loop())

    async def stop(self):
        if self.running():
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        self.task = None
        self.policy = None
        self.tuner.set_tweak("cpucap", False)
        self.tuner.set_tweak("gpu", False)

    def status(self):
        p = self.policy
        if not p:
            return None
        return {
            "bound": p.label,
            "cpu_cap_mhz": p.cap // 1000,
            "cpu_max_mhz": p.hi // 1000,
            "gpu_pinned": p.gpu_pin,
            "last_action": p.last_action,
        }

    def _reset(self):
        lo, hi = CpuCapTweak.stock_range_khz()
        self.policy = Policy(lo, hi) if hi else None

    async def _loop(self):
        sampler = _Sampler()
        sampler.core_loads()
        applied = (None, None)
        gpu_acc, core_acc = [], []
        next_decision = time.monotonic() + WINDOW_S
        try:
            while True:
                await asyncio.sleep(SAMPLE_S)
                app = self.get_app_id()
                if app != self.app_id:
                    self.app_id = app
                    self._reset()
                    gpu_acc, core_acc = [], []
                if not self.policy or not app:
                    continue
                self.fps.touch(app)
                gpu_acc.append(sampler.gpu_busy())
                loads = sampler.core_loads()
                if loads:
                    core_acc.append(max(loads))
                now = time.monotonic()
                if now < next_decision or not core_acc:
                    continue
                next_decision = now + WINDOW_S
                fps = self.fps.stats().get("fps")
                g = sum(gpu_acc) / len(gpu_acc)
                c = sum(core_acc) / len(core_acc)
                gpu_acc, core_acc = [], []
                cap, pin = self.policy.decide(g, c, fps, now)
                if (cap, pin) != applied:
                    try:
                        if cap >= self.policy.hi:
                            self.tuner.set_tweak("cpucap", False)
                        else:
                            self.tuner.set_tweak("cpucap", True, target_khz=cap)
                        self.tuner.set_tweak("gpu", pin)
                        applied = (cap, pin)
                        if self.log:
                            self.log.info(
                                f"auto: gpu {g:.0f}% core {c:.0f}% fps {fps} -> {self.policy.label}, "
                                f"cap {cap // 1000} MHz, gpu pin {pin} | {self.policy.last_action}"
                            )
                    except Exception as e:  # noqa: BLE001
                        if self.log:
                            self.log.warning(f"auto: apply failed: {e}")
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            crashlog.crash("Auto controller (reverted CPU cap and GPU pin to stock)")
            if self.log:
                self.log.error(f"auto controller crashed: {e}")
            self.tuner.set_tweak("cpucap", False)
            self.tuner.set_tweak("gpu", False)
