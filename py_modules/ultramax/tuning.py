"""UltraMax tuning engine.

Applies runtime-only tweaks (sysfs / procfs) to the Steam Deck and remembers the
original value of everything it touches so it can put it back exactly.

Safety properties
-----------------
* Nothing here goes past stock hardware limits: no overclock, no TDP raise,
  no undervolt. The GPU pin reads the maximum from the driver's own OD_RANGE.
* Every change lives in sysfs/procfs, so a reboot always returns the Deck to
  stock even if the plugin is removed or broken.
* Originals are recorded per tweak together with the kernel boot id. If the
  Deck rebooted since the state was saved, the saved state is discarded
  because the kernel already reset everything.

Can be used as a CLI (as root):
    python3 tuning.py status | apply <smooth|max> | revert
    (the adaptive "auto" mode needs the plugin running; the CLI applies only its static part)
"""

import glob
import json
import os
import re
import sys

STATE_DEFAULT = "/home/deck/homebrew/settings/UltraMax/state.json"

# ---------------------------------------------------------------- helpers


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def _selected(raw):
    """'always [madvise] never' -> 'madvise'; plain values pass through."""
    if raw is None:
        return None
    m = re.search(r"\[([^\]]+)\]", raw)
    return m.group(1) if m else raw


# ---------------------------------------------------------------- safety layer 1
#
# Every write the engine makes goes through _write(), which refuses anything
# that isn't on this allowlist. Fan control, voltage, power caps (TDP) and
# anything else that could push hardware past stock are simply not writable.

STOCK_GPU_MAX_MHZ = 1600       # Steam Deck LCD and OLED stock GPU maximum
STOCK_CPU_MAX_KHZ = 3_500_000  # Steam Deck stock CPU maximum
SUPPORTED_BOARDS = {"Jupiter", "Galileo"}  # LCD, OLED

_ALLOWED = [
    (re.compile(r"^/proc/sys/vm/(swappiness|compaction_proactiveness|page_lock_unfairness)$"), re.compile(r"^\d{1,3}$")),
    (re.compile(r"^/proc/sys/kernel/nmi_watchdog$"), re.compile(r"^[01]$")),
    (re.compile(r"^/sys/kernel/mm/transparent_hugepage/enabled$"), re.compile(r"^(always|madvise|never)$")),
    (re.compile(r"^/sys/kernel/mm/transparent_hugepage/shmem_enabled$"), re.compile(r"^(always|within_size|advise|never|deny|force)$")),
    (re.compile(r"^/sys/kernel/mm/transparent_hugepage/khugepaged/defrag$"), re.compile(r"^[01]$")),
    (re.compile(r"^/sys/devices/system/cpu/cpufreq/policy\d+/scaling_governor$"), re.compile(r"^[a-z_-]+$")),
    (re.compile(r"^/sys/devices/system/cpu/cpufreq/policy\d+/energy_performance_preference$"), re.compile(r"^[a-z_-]+$")),
    (re.compile(r"^/sys/devices/system/cpu/cpufreq/boost$"), re.compile(r"^[01]$")),
    (re.compile(r"^/sys/devices/system/cpu/cpufreq/policy\d+/scaling_max_freq$"), None),  # checked below
    (re.compile(r"^/sys/class/drm/card\d+/device/power_dpm_force_performance_level$"), re.compile(r"^(auto|manual|low|high|profile_standard|profile_min_sclk|profile_min_mclk|profile_peak)$")),
    (re.compile(r"^/sys/class/drm/card\d+/device/pp_od_clk_voltage$"), None),  # checked below
]


class SafetyError(RuntimeError):
    pass


def _check_write(path, value):
    value = str(value).strip()
    for pat, val in _ALLOWED:
        if not pat.match(path):
            continue
        if path.endswith("scaling_max_freq"):
            if not value.isdigit() or int(value) > STOCK_CPU_MAX_KHZ:
                raise SafetyError(f"refused CPU clock {value} kHz (stock max {STOCK_CPU_MAX_KHZ})")
            return
        if path.endswith("pp_od_clk_voltage"):
            # Only SCLK (GPU core clock) edits within stock, commit and reset.
            # Voltage ('vc'/'vo'), memory clock ('m') and anything else are refused.
            if value in ("c", "r"):
                return
            m = re.match(r"^s [01] (\d+)$", value)
            if m and int(m.group(1)) <= STOCK_GPU_MAX_MHZ:
                return
            raise SafetyError(f"refused GPU clock command '{value}'")
        if val is None or val.match(value):
            return
        raise SafetyError(f"refused value '{value}' for {path}")
    raise SafetyError(f"refused write to non-allowlisted path {path}")


def _write(path, value):
    real = os.path.realpath(path) if not path.startswith("/proc/") else path
    # sysfs symlinks (card0/device -> /sys/devices/pci...) are checked by the
    # path we were given; the realpath must still be inside /sys or /proc.
    if not (real.startswith("/sys/") or real.startswith("/proc/")) and not os.environ.get("ULTRAMAX_TEST_ROOT"):
        raise SafetyError(f"refused write outside /sys and /proc: {real}")
    check = path
    root = os.environ.get("ULTRAMAX_TEST_ROOT")
    if root and check.startswith(root):
        check = check[len(root):]
    _check_write(check, value)
    with open(path, "w") as f:
        f.write(str(value))


def is_supported_device():
    """Only tune real Steam Decks; anything else gets stats only."""
    if os.environ.get("ULTRAMAX_TEST_ROOT"):
        return True
    return (_read("/sys/class/dmi/id/board_name") or "") in SUPPORTED_BOARDS


def boot_id():
    return _read("/proc/sys/kernel/random/boot_id") or "unknown"


def find_gpu_device():
    for card in sorted(glob.glob("/sys/class/drm/card*/device")):
        if _read(os.path.join(card, "vendor")) == "0x1002" and os.path.exists(
            os.path.join(card, "power_dpm_force_performance_level")
        ):
            return card
    return None


# ---------------------------------------------------------------- tweaks
#
# Each tweak exposes apply(rec) and revert(rec). `rec` is a dict persisted in
# the state file; apply() stores whatever revert() needs in it.


class SysctlSetTweak:
    """Writes fixed values to a list of files, recording originals."""

    def __init__(self, tid, label, desc, writes):
        self.id, self.label, self.desc, self.writes = tid, label, desc, writes

    def available(self):
        return any(os.path.exists(p) for p, _ in self.writes)

    def apply(self, rec):
        orig = rec.setdefault("originals", {})
        done = []
        for path, value in self.writes:
            if not os.path.exists(path):
                continue
            cur = _selected(_read(path))
            if path not in orig:
                orig[path] = cur
            try:
                _write(path, value)
                done.append(path)
            except OSError as e:
                rec.setdefault("errors", []).append(f"{path}: {e}")
        return done

    def revert(self, rec):
        for path, value in (rec.get("originals") or {}).items():
            if value is None:
                continue
            try:
                _write(path, value)
            except OSError:
                pass


MEM_TWEAK = SysctlSetTweak(
    "mem",
    "Memory tuning",
    "Low swappiness, transparent hugepages, no proactive compaction. "
    "Mostly cuts stutter / 1% lows, small effect on average FPS.",
    [
        ("/proc/sys/vm/swappiness", "1"),
        ("/sys/kernel/mm/transparent_hugepage/enabled", "always"),
        ("/sys/kernel/mm/transparent_hugepage/khugepaged/defrag", "0"),
        ("/sys/kernel/mm/transparent_hugepage/shmem_enabled", "advise"),
        ("/proc/sys/vm/compaction_proactiveness", "0"),
        ("/proc/sys/vm/page_lock_unfairness", "1"),
    ],
)

WATCHDOG_TWEAK = SysctlSetTweak(
    "watchdog",
    "NMI watchdog off",
    "Stops the kernel's periodic lockup detector interrupt. Tiny CPU saving.",
    [("/proc/sys/kernel/nmi_watchdog", "0")],
)


class CpuPerfTweak:
    id = "cpu"
    label = "CPU performance governor"
    desc = (
        "Keeps CPU cores at high clocks instead of ramping. Helps CPU-bound games; "
        "costs battery and can take a little power budget from the GPU."
    )

    def available(self):
        return bool(glob.glob("/sys/devices/system/cpu/cpufreq/policy*/scaling_governor"))

    def apply(self, rec):
        orig = rec.setdefault("originals", {})
        for pol in sorted(glob.glob("/sys/devices/system/cpu/cpufreq/policy*")):
            gov = os.path.join(pol, "scaling_governor")
            avail = (_read(os.path.join(pol, "scaling_available_governors")) or "").split()
            if "performance" in avail:
                orig.setdefault(gov, _read(gov))
                try:
                    _write(gov, "performance")
                except OSError as e:
                    rec.setdefault("errors", []).append(f"{gov}: {e}")
            epp = os.path.join(pol, "energy_performance_preference")
            if os.path.exists(epp):
                # With the performance governor amd-pstate-epp pins EPP itself;
                # record it anyway so revert restores the exact value.
                orig.setdefault(epp, _read(epp))
                try:
                    _write(epp, "performance")
                except OSError:
                    pass
        boost = "/sys/devices/system/cpu/cpufreq/boost"
        if os.path.exists(boost):
            orig.setdefault(boost, _read(boost))
            try:
                _write(boost, "1")
            except OSError:
                pass

    def revert(self, rec):
        orig = rec.get("originals") or {}
        # Governors must be restored before EPP (EPP is read-only under 'performance').
        ordered = sorted(orig.items(), key=lambda kv: 0 if kv[0].endswith("scaling_governor") else 1)
        for path, value in ordered:
            if value is None:
                continue
            try:
                _write(path, value)
            except OSError:
                pass


class GpuPinTweak:
    id = "gpu"
    label = "Pin GPU at stock max clock"
    desc = (
        "Holds the GPU at its stock maximum (1600 MHz on the OLED) instead of "
        "ramping up and down. Steadier frametimes; the TDP limit still applies. "
        "Overrides Steam's own GPU clock slider while active."
    )

    def available(self):
        dev = find_gpu_device()
        return bool(dev and os.path.exists(os.path.join(dev, "pp_od_clk_voltage")))

    @staticmethod
    def _parse_od(text):
        cur, rng = {}, None
        section = None
        for line in (text or "").splitlines():
            line = line.strip()
            if line.endswith(":"):
                section = line[:-1]
                continue
            if section == "OD_SCLK":
                m = re.match(r"(\d+):\s*(\d+)\s*[Mm][Hh]z", line)
                if m:
                    cur[int(m.group(1))] = int(m.group(2))
            elif section == "OD_RANGE" and line.upper().startswith("SCLK"):
                nums = re.findall(r"(\d+)\s*[Mm][Hh]z", line)
                if len(nums) >= 2:
                    rng = (int(nums[0]), int(nums[1]))
        return cur, rng

    def apply(self, rec):
        dev = find_gpu_device()
        level_p = os.path.join(dev, "power_dpm_force_performance_level")
        od_p = os.path.join(dev, "pp_od_clk_voltage")
        cur, rng = self._parse_od(_read(od_p))
        if not rng:
            raise RuntimeError("driver did not report an SCLK range; not touching the GPU")
        if "level" not in rec:
            rec["level"] = _read(level_p)
            rec["sclk"] = {str(k): v for k, v in cur.items()}
        # Stock maximum straight from the driver, never above the Deck's 1600 MHz
        # even if the driver reports a wider (unlocked) range.
        top = min(rng[1], STOCK_GPU_MAX_MHZ)
        _write(level_p, "manual")
        _write(od_p, f"s 0 {top}")
        _write(od_p, f"s 1 {top}")
        _write(od_p, "c")
        if _read(level_p) != "manual":
            raise RuntimeError("GPU did not accept manual clock mode; left at stock")
        rec["pinned_mhz"] = top

    def revert(self, rec):
        dev = find_gpu_device()
        if not dev:
            return
        level_p = os.path.join(dev, "power_dpm_force_performance_level")
        od_p = os.path.join(dev, "pp_od_clk_voltage")
        level = rec.get("level") or "auto"
        try:
            if level == "manual" and rec.get("sclk"):
                # Steam's GPU slider was in use before: put its values back.
                for idx, mhz in sorted(rec["sclk"].items()):
                    _write(od_p, f"s {idx} {mhz}")
                _write(od_p, "c")
            else:
                _write(od_p, "r")
                _write(od_p, "c")
            _write(level_p, level)
        except OSError:
            try:
                _write(level_p, "auto")
            except OSError:
                pass


class CpuCapTweak:
    """Lowers the CPU's max frequency (never raises it past stock) so the
    shared 15 W budget goes to the GPU. Driven by the Auto controller."""

    id = "cpucap"
    label = "Adaptive CPU clock cap"
    desc = (
        "Auto mode only: caps CPU clocks when the game is GPU-bound so more of the "
        "15 W budget reaches the GPU, and lifts the cap when the CPU is the bottleneck."
    )

    @staticmethod
    def policies():
        return sorted(glob.glob("/sys/devices/system/cpu/cpufreq/policy*"))

    @staticmethod
    def stock_range_khz():
        pols = CpuCapTweak.policies()
        if not pols:
            return None, None
        lo = _read(os.path.join(pols[0], "cpuinfo_min_freq"))
        hi = _read(os.path.join(pols[0], "cpuinfo_max_freq"))
        return (int(lo) if lo else None), (int(hi) if hi else None)

    def available(self):
        return bool(self.policies())

    def apply(self, rec):
        orig = rec.setdefault("originals", {})
        lo, hi = self.stock_range_khz()
        target = int(rec.get("target_khz") or hi)
        hi = min(hi, STOCK_CPU_MAX_KHZ)
        target = max(lo or 0, min(hi, target))  # clamp to stock range
        for pol in self.policies():
            path = os.path.join(pol, "scaling_max_freq")
            orig.setdefault(path, _read(path))
            _write(path, target)
            if _read(path) not in (str(target), None):
                raise RuntimeError(f"{path} did not accept {target}")
        rec["target_khz"] = target

    def revert(self, rec):
        for path, value in (rec.get("originals") or {}).items():
            if value is not None:
                try:
                    _write(path, value)
                except OSError:
                    pass


TWEAKS = {t.id: t for t in (MEM_TWEAK, CpuPerfTweak(), GpuPinTweak(), WATCHDOG_TWEAK, CpuCapTweak())}

PRESETS = {
    "off": [],
    "smooth": ["mem"],
    "max": ["mem", "cpu", "gpu", "watchdog"],
    # Auto: static base; the controller adds/removes "gpu" and "cpucap" live.
    "auto": ["mem", "watchdog"],
}

DYNAMIC = {"auto": ["gpu", "cpucap"]}

PRESET_LABELS = {
    "off": "Off (stock)",
    "smooth": "Smooth (memory tuning only)",
    "max": "Max (everything, fixed)",
    "auto": "Auto (adaptive, recommended)",
}

# ---------------------------------------------------------------- engine


class Tuner:
    def __init__(self, state_path=STATE_DEFAULT):
        self.state_path = state_path
        self.state = self._load()

    def _load(self):
        try:
            with open(self.state_path) as f:
                st = json.load(f)
        except (OSError, ValueError):
            st = {}
        if st.get("boot_id") != boot_id():
            # Rebooted: the kernel already restored stock values.
            st = {}
        st.setdefault("boot_id", boot_id())
        st.setdefault("applied", {})
        return st

    def _save(self):
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.state, f, indent=1)
        os.replace(tmp, self.state_path)

    def applied(self):
        return list(self.state["applied"].keys())

    def set_preset(self, preset):
        if preset != "off" and not is_supported_device():
            self.set_preset("off")
            return ["Not a Steam Deck (board name not Jupiter/Galileo); tuning disabled, stats only."]
        want = [t for t in PRESETS.get(preset, []) if TWEAKS[t].available()]
        # Dynamic tweaks already applied by a controller are left in place.
        keep = [t for t in DYNAMIC.get(preset, []) if t in self.state["applied"]]
        errors = []
        for tid in [t for t in self.applied() if t not in want and t not in keep]:
            TWEAKS[tid].revert(self.state["applied"].pop(tid))
            self._save()
        for tid in want:
            rec = self.state["applied"].get(tid, {})
            try:
                TWEAKS[tid].apply(rec)
                self.state["applied"][tid] = rec
            except Exception as e:  # noqa: BLE001 - report, keep going
                errors.append(f"{TWEAKS[tid].label}: {e}")
                try:
                    TWEAKS[tid].revert(rec)
                except Exception:  # noqa: BLE001
                    pass
            self._save()
        return errors

    def set_tweak(self, tid, on, **params):
        """Turn one tweak on/off (or update its parameters) on the fly."""
        t = TWEAKS[tid]
        if on:
            if not t.available() or not is_supported_device():
                return False
            rec = self.state["applied"].get(tid, {})
            rec.update(params)
            t.apply(rec)
            self.state["applied"][tid] = rec
        elif tid in self.state["applied"]:
            t.revert(self.state["applied"].pop(tid))
        else:
            return True
        self._save()
        return True

    def revert_all(self):
        return self.set_preset("off")

    def describe(self):
        out = []
        for tid, t in TWEAKS.items():
            rec = self.state["applied"].get(tid)
            out.append(
                {
                    "id": tid,
                    "label": t.label,
                    "desc": t.desc,
                    "available": t.available(),
                    "applied": rec is not None,
                    "detail": (
                        f"{rec.get('pinned_mhz')} MHz" if rec and rec.get("pinned_mhz")
                        else f"{int(rec['target_khz']) // 1000} MHz" if rec and rec.get("target_khz") else ""
                    ),
                }
            )
        return out


def _main(argv):
    if os.geteuid() != 0:
        print("run as root (sudo)", file=sys.stderr)
        return 1
    tuner = Tuner(os.environ.get("ULTRAMAX_STATE", STATE_DEFAULT))
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "apply":
        preset = argv[2] if len(argv) > 2 else "max"
        if preset not in PRESETS:
            print(f"unknown preset {preset}; use one of {list(PRESETS)}", file=sys.stderr)
            return 2
        for e in tuner.set_preset(preset):
            print("warning:", e)
    elif cmd == "revert":
        tuner.revert_all()
    for t in tuner.describe():
        mark = "ON " if t["applied"] else ("off" if t["available"] else "n/a")
        print(f"[{mark}] {t['label']} {t['detail']}")
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
