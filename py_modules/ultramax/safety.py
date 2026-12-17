"""Safety layers 2 and 3: temperature / hardware health monitoring.

The Deck's own firmware protections (SMU thermal throttling near 100 °C,
hardware thermal shutdown, Valve's fan curve, battery charge controller) are
never touched by UltraMax. These checks sit *on top of* them and back the
plugin off well before those limits are reached.

Thresholds (°C)                      APU (CPU Tctl / GPU edge)   Battery
  STEP DOWN to Smooth (5 s sustained)        88                    42
  STOCK + 10 min lockout (immediate)         93                    45
  Release (after lockout, 60 s sustained)  < 75                  < 38
Also: fan reading 0 RPM while the APU is above 70 °C for 10 s -> stock + lockout.
Also: no temperature sensor readable -> tuning disabled (fail closed).
"""

import glob
import os

from .tuning import _read

APU_SOFT_C = 88.0
APU_HARD_C = 93.0
APU_RELEASE_C = 75.0
BAT_SOFT_C = 42.0
BAT_HARD_C = 45.0
BAT_RELEASE_C = 38.0
SOFT_HOLD_S = 5.0
FAN_STALL_HOLD_S = 10.0
FAN_STALL_APU_C = 70.0
LOCKOUT_S = 600.0
RELEASE_HOLD_S = 60.0


def _hwmon(name):
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        if _read(os.path.join(h, "name")) == name:
            return h
    return None


def _milli(path):
    v = _read(path)
    try:
        return float(v) / 1000.0
    except (TypeError, ValueError):
        return None


def read_health():
    """Returns {'apu_c', 'bat_c', 'fan_rpm'}; None where a sensor is missing."""
    temps = []
    for name in ("k10temp", "amdgpu"):
        h = _hwmon(name)
        if h:
            t = _milli(os.path.join(h, "temp1_input"))
            if t is not None:
                temps.append(t)
    bat_c = None
    for bat in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        v = _read(os.path.join(bat, "temp"))  # tenths of °C
        try:
            bat_c = float(v) / 10.0
            break
        except (TypeError, ValueError):
            pass
    fan = None
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        p = os.path.join(h, "fan1_input")
        if os.path.exists(p):
            try:
                fan = float(_read(p))
            except (TypeError, ValueError):
                pass
            break
    return {"apu_c": max(temps) if temps else None, "bat_c": bat_c, "fan_rpm": fan}


class ThermalGuard:
    """Pure state machine; feed it readings with update(), read .level.

    level: "ok"       -> no restriction
           "soft"     -> cap tuning at Smooth (no CPU/GPU clock changes)
           "lockout"  -> everything at stock, no tuning until cooled down
    """

    def __init__(self):
        self.level = "ok"
        self.reason = ""
        self.lockout_until = 0.0
        self._soft_since = None
        self._stall_since = None
        self._cool_since = None
        self.trips = 0

    def _lock(self, now, reason):
        if self.level != "lockout":
            self.trips += 1
        self.level = "lockout"
        self.reason = reason
        self.lockout_until = now + LOCKOUT_S
        self._cool_since = None

    def update(self, h, now):
        apu, bat, fan = h.get("apu_c"), h.get("bat_c"), h.get("fan_rpm")

        if apu is None:
            # Fail closed: if we can't see the temperature, don't tune.
            self._lock(now, "APU temperature sensor unreadable")
            return self.level

        # --- hard trips (immediate)
        if apu >= APU_HARD_C:
            self._lock(now, f"APU {apu:.0f} °C ≥ {APU_HARD_C:.0f} °C")
            return self.level
        if bat is not None and bat >= BAT_HARD_C:
            self._lock(now, f"battery {bat:.0f} °C ≥ {BAT_HARD_C:.0f} °C")
            return self.level
        if fan is not None and fan < 1 and apu >= FAN_STALL_APU_C:
            self._stall_since = self._stall_since or now
            if now - self._stall_since >= FAN_STALL_HOLD_S:
                self._lock(now, f"fan reads 0 RPM at {apu:.0f} °C")
                return self.level
        else:
            self._stall_since = None

        # --- lockout release: time served AND cool for a sustained period
        if self.level == "lockout":
            cool = apu < APU_RELEASE_C and (bat is None or bat < BAT_RELEASE_C)
            if cool:
                self._cool_since = self._cool_since or now
            else:
                self._cool_since = None
            if now >= self.lockout_until and self._cool_since and now - self._cool_since >= RELEASE_HOLD_S:
                self.level, self.reason = "ok", ""
            return self.level

        # --- soft limit (sustained)
        hot = apu >= APU_SOFT_C or (bat is not None and bat >= BAT_SOFT_C)
        if hot:
            self._soft_since = self._soft_since or now
            if now - self._soft_since >= SOFT_HOLD_S:
                self.level = "soft"
                self.reason = f"running warm (APU {apu:.0f} °C" + (f", battery {bat:.0f} °C)" if bat else ")")
                self._cool_since = None
        else:
            self._soft_since = None
            if self.level == "soft":
                if apu < APU_RELEASE_C and (bat is None or bat < BAT_RELEASE_C):
                    self._cool_since = self._cool_since or now
                    if now - self._cool_since >= RELEASE_HOLD_S:
                        self.level, self.reason = "ok", ""
                else:
                    self._cool_since = None
        return self.level


def limit_mode(mode, level):
    """Most aggressive preset allowed at a given guard level."""
    if level == "lockout":
        return "off"
    if level == "soft" and mode in ("max", "auto"):
        return "smooth"
    return mode
