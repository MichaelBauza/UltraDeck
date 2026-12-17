"""Safety layer 3: an independent guardian process.

Started by the plugin as a transient systemd service (`ultramax-guardian`),
running the system's own python3, completely separate from Decky. Every 2 s:

  * If the plugin stops sending its heartbeat for 20 s (crashed, hung, Decky
    killed) while tweaks are applied -> revert everything to stock.
  * If the APU reaches 95 °C or the battery 47 °C (backstop above the
    plugin's own 93 / 45 °C limits) -> revert to stock and write a lockout
    file the plugin must honor for 10 minutes.
  * If the temperature can't be read while tweaks are applied -> revert.
  * Exits by itself once the plugin is gone and nothing is applied.
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ultramax.safety import LOCKOUT_S, read_health  # noqa: E402
from ultramax.tuning import Tuner  # noqa: E402

HEARTBEAT_STALE_S = 20.0
EXIT_AFTER_S = 120.0
APU_EMERGENCY_C = 95.0
BAT_EMERGENCY_C = 47.0


LOG_FILE = None


def log(msg):
    print(f"ultramax-guardian: {msg}", flush=True)  # goes to the journal
    if LOG_FILE:
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
            os.chmod(LOG_FILE, 0o644)
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True)
    ap.add_argument("--heartbeat", required=True)
    ap.add_argument("--lockout", required=True)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    global LOG_FILE
    LOG_FILE = a.log
    log("started")
    while True:
        time.sleep(2)
        try:
            age = time.time() - os.path.getmtime(a.heartbeat)
        except OSError:
            age = 1e9
        tuner = Tuner(a.state)
        applied = tuner.applied()
        h = read_health()
        apu, bat = h["apu_c"], h["bat_c"]
        emergency = None
        if apu is None:
            emergency = "APU temperature unreadable"
        elif apu >= APU_EMERGENCY_C:
            emergency = f"APU {apu:.0f} °C"
        elif bat is not None and bat >= BAT_EMERGENCY_C:
            emergency = f"battery {bat:.0f} °C"

        if applied and emergency:
            tuner.revert_all()
            with open(a.lockout, "w") as f:
                json.dump({"until": time.time() + LOCKOUT_S, "reason": f"guardian: {emergency}"}, f)
            log(f"EMERGENCY {emergency}: reverted {applied} to stock, lockout {LOCKOUT_S:.0f}s")
        elif applied and age > HEARTBEAT_STALE_S:
            tuner.revert_all()
            log(f"plugin heartbeat lost ({age:.0f}s): reverted {applied} to stock")
        elif not applied and age > EXIT_AFTER_S:
            log("plugin gone and nothing applied; exiting")
            return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        import traceback
        log("GUARDIAN CRASHED:\n" + traceback.format_exc())
        raise
