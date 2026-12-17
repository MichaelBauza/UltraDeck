"""Hardware stats for the Steam Deck read straight from sysfs/procfs."""

import glob
import os
import time

from .tuning import _read, _selected, find_gpu_device


def _num(path, scale=1.0):
    v = _read(path)
    try:
        return float(v) / scale
    except (TypeError, ValueError):
        return None


def _hwmon_by_name():
    out = {}
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        name = _read(os.path.join(h, "name"))
        if name:
            out.setdefault(name, h)
    return out


class Metrics:
    def __init__(self):
        self._prev_cpu = None
        self._gpu = find_gpu_device()

    def _cpu_load(self):
        line = (_read("/proc/stat") or "").splitlines()[0].split()[1:]
        vals = [int(x) for x in line]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        total = sum(vals)
        load = None
        if self._prev_cpu:
            dt, di = total - self._prev_cpu[0], idle - self._prev_cpu[1]
            if dt > 0:
                load = round(100.0 * (dt - di) / dt, 1)
        self._prev_cpu = (total, idle)
        return load

    def read(self):
        hw = _hwmon_by_name()
        amd = hw.get("amdgpu")
        k10 = hw.get("k10temp")
        fan = None
        for name in ("steamdeck_hwmon", "jupiter", "galileo"):
            if name in hw:
                fan = hw[name]
                break
        if fan is None:
            for h in hw.values():
                if os.path.exists(os.path.join(h, "fan1_input")):
                    fan = h
                    break

        m = {"time": time.time()}

        # CPU
        freqs = [_num(p, 1000) for p in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq")]
        freqs = [f for f in freqs if f]
        m["cpu_load"] = self._cpu_load()
        m["cpu_mhz_avg"] = round(sum(freqs) / len(freqs)) if freqs else None
        m["cpu_mhz_max"] = round(max(freqs)) if freqs else None
        m["cpu_temp"] = _num(os.path.join(k10, "temp1_input"), 1000) if k10 else None
        m["cpu_governor"] = _read("/sys/devices/system/cpu/cpufreq/policy0/scaling_governor")
        m["cpu_epp"] = _read("/sys/devices/system/cpu/cpufreq/policy0/energy_performance_preference")

        # GPU / APU
        g = self._gpu
        m["gpu_load"] = _num(os.path.join(g, "gpu_busy_percent")) if g else None
        m["gpu_mhz"] = None
        if amd:
            hz = _num(os.path.join(amd, "freq1_input"))
            if hz:
                m["gpu_mhz"] = round(hz / 1e6)
        if m["gpu_mhz"] is None and g:
            for line in (_read(os.path.join(g, "pp_dpm_sclk")) or "").splitlines():
                if line.strip().endswith("*"):
                    try:
                        m["gpu_mhz"] = int(line.split(":")[1].lower().split("mhz")[0])
                    except (IndexError, ValueError):
                        pass
        m["gpu_temp"] = _num(os.path.join(amd, "temp1_input"), 1000) if amd else None
        m["gpu_level"] = _read(os.path.join(g, "power_dpm_force_performance_level")) if g else None
        m["vram_used_mb"] = _num(os.path.join(g, "mem_info_vram_used"), 1 << 20) if g else None
        m["vram_total_mb"] = _num(os.path.join(g, "mem_info_vram_total"), 1 << 20) if g else None

        # Power: APU package power + TDP limits (µW)
        if amd:
            p = _num(os.path.join(amd, "power1_average"), 1e6)
            if p is None:
                p = _num(os.path.join(amd, "power1_input"), 1e6)
            m["apu_watts"] = round(p, 1) if p is not None else None
            m["tdp_slow_w"] = _num(os.path.join(amd, "power1_cap"), 1e6)
            m["tdp_fast_w"] = _num(os.path.join(amd, "power2_cap"), 1e6)
        else:
            m["apu_watts"] = m["tdp_slow_w"] = m["tdp_fast_w"] = None

        m["fan_rpm"] = _num(os.path.join(fan, "fan1_input")) if fan else None

        # Memory
        mi = {}
        for line in (_read("/proc/meminfo") or "").splitlines():
            k, _, v = line.partition(":")
            try:
                mi[k] = int(v.split()[0]) / 1024.0  # MiB
            except (IndexError, ValueError):
                pass
        tot, avail = mi.get("MemTotal"), mi.get("MemAvailable")
        m["ram_total_mb"] = round(tot) if tot else None
        m["ram_used_mb"] = round(tot - avail) if tot and avail is not None else None
        st, sf = mi.get("SwapTotal"), mi.get("SwapFree")
        m["swap_total_mb"] = round(st) if st is not None else None
        m["swap_used_mb"] = round(st - sf) if st is not None and sf is not None else None
        m["swappiness"] = _read("/proc/sys/vm/swappiness")
        m["thp"] = _selected(_read("/sys/kernel/mm/transparent_hugepage/enabled"))

        # Battery
        bat = (sorted(glob.glob("/sys/class/power_supply/BAT*")) or [None])[0]
        if bat:
            m["bat_pct"] = _num(os.path.join(bat, "capacity"))
            m["bat_status"] = _read(os.path.join(bat, "status"))
            watts = _num(os.path.join(bat, "power_now"), 1e6)
            if watts is None:
                i, v = _num(os.path.join(bat, "current_now"), 1e6), _num(os.path.join(bat, "voltage_now"), 1e6)
                watts = i * v if i is not None and v is not None else None
            m["bat_watts"] = round(abs(watts), 1) if watts is not None else None
            # time left: energy_now (µWh) / power, or charge_now (µAh) / current
            mins = None
            e, pw = _num(os.path.join(bat, "energy_now")), _num(os.path.join(bat, "power_now"))
            if e and pw:
                mins = 60.0 * e / pw
            else:
                c, i = _num(os.path.join(bat, "charge_now")), _num(os.path.join(bat, "current_now"))
                if c and i:
                    mins = 60.0 * c / abs(i)
            m["bat_minutes"] = round(mins) if mins and m["bat_status"] == "Discharging" else None
        else:
            m["bat_pct"] = m["bat_status"] = m["bat_watts"] = m["bat_minutes"] = None

        return m
