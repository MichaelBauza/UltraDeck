# UltraMax for Steam Deck OLED

A Decky Loader plugin that tunes SteamOS for performance while a game runs, and shows
live stats in the Quick Access menu (the `...` button).

- **One switch** turns it on or off. With nothing running, the Deck stays at stock to save battery.
- **Modes:** *Auto* (adaptive, default), *Max* (everything on, fixed) or *Smooth* (memory tuning only). Set a default, and override it per game.
- **Live stats:** FPS (1 s average, 1% low, frametime), CPU load/clock/temp/governor, GPU load/clock/temp/VRAM,
  APU power and TDP limits, fan RPM, RAM and swap, battery %, draw and time left.
- **Fully reversible:** every change is a runtime kernel setting. Turning UltraMax off, uninstalling, or simply
  rebooting puts the Deck back to stock.

> **Decky missing from the side panel?** See [Troubleshooting](#troubleshooting-decky-disappeared-from-the-side-panel).

## Install (copy and paste)

Everything below runs on the Deck in **Desktop Mode** (hold Power > *Switch to Desktop*), in the **Konsole**
app (Application Launcher > System > Konsole). To paste in Konsole: **Ctrl+Shift+V**.

### Step 1: set a sudo password (one time only)

SteamOS ships without one, and the installer needs it. Skip this if you've already set one.

```bash
passwd
```

Type a new password twice. Nothing appears on screen while you type; that's normal. Remember it, since every
`sudo` command asks for it.

### Step 2: install Decky Loader (skip if you already have it)

```bash
curl -L https://github.com/SteamDeckHomebrew/decky-installer/releases/latest/download/install_release.sh | sh
```

### Step 3: install UltraMax

**If this repo is public**, one command does it:

```bash
curl -fsSL https://raw.githubusercontent.com/MichaelBauza/UltraDeck/main/scripts/install.sh | bash
```

**If this repo is private**, that command can't download it. Instead:

1. Open this page in the Deck's web browser, sign in to GitHub, and click **Code > Download ZIP**.
2. Run:
   ```bash
   cd ~/Downloads
   unzip -o UltraDeck-main.zip
   bash UltraDeck-main/scripts/install.sh UltraDeck-main.zip
   ```

Either way, the installer asks for your sudo password once, copies the plugin to
`~/homebrew/plugins/UltraMax`, and restarts Decky.

<details>
<summary>What the installer runs with sudo (if you'd rather do it by hand)</summary>

```bash
# from inside the unzipped UltraDeck-main folder
sudo rm -rf ~/homebrew/plugins/UltraMax
sudo mkdir -p ~/homebrew/plugins/UltraMax
sudo cp -r plugin.json package.json main.py py_modules dist LICENSE README.md ~/homebrew/plugins/UltraMax/
sudo install -m 0755 scripts/uninstall.sh ~/homebrew/plugins/UltraMax/uninstall.sh
sudo install -m 0755 scripts/ultramax ~/homebrew/plugins/UltraMax/ultramax
sudo systemctl restart plugin_loader
```
</details>

### Step 4: use it

Go back to Gaming Mode (desktop icon *Return to Gaming Mode*), press **`...`**, open the **Decky (plug)** tab,
pick **UltraMax** and flip the switch on. It starts in *Auto* mode.

**Updating:** from v1.2 on, open UltraMax in the Quick Access menu and scroll to **Updates**. It shows your
version and the latest one on GitHub. Press **Update**, then **Confirm**. UltraMax downloads the new version, checks
it's complete and error-free before touching anything, keeps your settings and logs, saves the old version, and
restarts Decky (a few seconds). If a new version misbehaves, **Roll back** restores the previous one. The updater
needs this repo to be public, or a read-only GitHub token saved in `~/homebrew/settings/UltraMax/github_token`.
You can also still update by running Step 3 again. The plugin lives in `~/homebrew`, which SteamOS updates don't touch.
If an update ever breaks Decky itself, rerun Step 2; your UltraMax settings are kept.

## What it changes (all within stock hardware limits)

| Tweak | Mode | What it does |
|---|---|---|
| Memory tuning | All modes | `vm.swappiness=1`, transparent hugepages `always`, khugepaged defrag off, `compaction_proactiveness=0`, `page_lock_unfairness=1`, shmem hugepages `advise` |
| CPU performance governor | Max only | `performance` governor / EPP, boost on |
| GPU pinned at stock max | Max, Auto (when GPU-bound) | Holds the GPU at the driver's own maximum (1600 MHz on the OLED) instead of ramping |
| NMI watchdog off | Max, Auto | Removes a periodic kernel interrupt |
| Adaptive CPU cap | Auto | Lowers the CPU's max clock when that frees power for the GPU (see above) |

**Not included:** overclocking, raising TDP past 15 W, undervolting, `mitigations=off`. Those go past stock limits
or survive reboots, and are left out unless you explicitly decide you want them.

## Auto mode: how it squeezes the 15 W budget

The OLED's CPU and GPU share one ~15 W power budget, and that budget, not clock limits, is what usually caps FPS.
Auto mode runs a live control loop while a game plays:

1. Every 0.25 s it samples GPU busy % and per-core CPU load. Every 2 s it decides whether the game is
   **GPU-bound** (GPU ≥ 90 % busy), **CPU-bound** (a core ≥ 90 % while the GPU waits) or has **headroom**.
2. **GPU-bound:** it pins the GPU at its stock max and steps the CPU's clock *cap* down 200 MHz at a time. Every
   CPU watt saved goes to the GPU, which then clocks higher.
3. **Every step is verified against real FPS** (read from gamescope). If FPS falls more than 3 % or a core
   saturates, the step is undone and it waits 30 s before trying again. That hill-climb settles on the lowest
   CPU clock that costs this game nothing, and it keeps re-checking as scenes change.
4. **CPU-bound:** it lifts the cap immediately and releases the GPU pin so the CPU gets the power.
5. **Headroom** (frame-limited, menus): the same lowering cuts power and heat while FPS stays the same.

It never raises anything past stock: the CPU cap only goes *down* from 3.5 GHz (floor 1.4 GHz, or 2.0 GHz if
FPS can't be read), and the GPU pin is the driver's own stock maximum. The panel shows what it currently thinks
the game is bound by, the current cap, and its last decision.

## Safety: three independent layers

UltraMax never touches the Deck's own protections: Valve's fan curve, the power (TDP) limit, voltages, the chip's
built-in thermal throttling near 100 °C, its hardware thermal shutdown, and the battery charge controller all stay
exactly as stock. On top of those, UltraMax adds three layers of its own:

**Layer 1: hard limits on every write.** Every change goes through one function with an allowlist.
- It refuses any GPU clock above 1600 MHz or CPU clock above 3.5 GHz (the stock maximums), even if the driver
  would accept more.
- It refuses all voltage, memory clock, fan and TDP files outright.
- Each change is read back to confirm it took; if not, that tweak is undone.
- Tuning only runs on a real Steam Deck (board name Jupiter or Galileo); anything else gets stats only.

**Layer 2: thermal guard inside the plugin** (checks every second).

| Condition | Action |
|---|---|
| APU ≥ 88 °C or battery ≥ 42 °C for 5 s | Ease off: Auto/Max drop to Smooth (no CPU/GPU clock changes) |
| APU ≥ 93 °C or battery ≥ 45 °C | Everything back to stock immediately, locked for at least 10 min |
| Fan reads 0 RPM while APU ≥ 70 °C for 10 s | Back to stock + lockout |
| No temperature sensor readable | Never tunes (fails closed) |
| Release | Only after the lockout time **and** 60 s below 75 °C APU / 38 °C battery |

You get a notification each time it steps in, and the panel shows its state, temperatures and reason.

**Layer 3: an independent guardian process.** A separate system service (`ultramax-guardian`), outside Decky,
checks every 2 seconds:
- If the plugin crashes or hangs (no heartbeat for 20 s), it reverts everything to stock.
- If the APU hits 95 °C or the battery 47 °C, it reverts to stock and forces a 10-minute lockout. This backs up
  layer 2 in case it somehow fails.
- If the guardian isn't running, Auto and Max are disabled and only Smooth (memory tuning) is allowed.

**And always:** all changes are runtime-only, so a reboot returns the Deck to 100% stock. Turning UltraMax
off, Decky unloading the plugin, or uninstalling also reverts everything.

To see what the guardian did: `journalctl -u ultramax-guardian`.

## What to expect (honest version)

The Deck OLED's biggest FPS limit is its fixed 15 W power budget, which no software tweak within stock limits
raises. Realistic results:

- **Stutter / 1% lows:** the most noticeable win, mostly from the memory tuning and the pinned GPU clock.
- **Average FPS:** *Auto* helps most in GPU-heavy games that hit the 15 W limit, where shifting CPU power to the GPU
  can add a few to roughly 10%+ depending on the game. CPU-heavy games gain little, because there's no spare budget
  to shift. These are estimates until measured on a real Deck.
- **Battery:** *Max* mode draws more power and runs warmer. *Smooth* costs almost nothing.
- Pinning the GPU overrides Steam's own "Manual GPU clock" slider while active. In a few power-bound games,
  *Max* can be slightly slower than *Smooth* because the CPU takes budget from the GPU; that's what the per-game
  setting is for.

For bigger gains, turn on the **Upscaler (UltraScale)** section of the panel. It renders games below 1280x800,
rebuilds the image with FSR at a sharpness tuned per preset, and records measured FPS per game. The
*Performance* preset targets about +50% FPS in GPU-bound games (estimate: +41% to +55%). The *Target FPS* mode
picks the sharpest preset that holds your frame rate, learning per game. Details, the DLSS comparison and the
quality sweep are in [UPSCALER.md](UPSCALER.md).

FPS comes from gamescope's per-app frame statistics, which need Gaming Mode on a recent SteamOS (3.7+).
On older builds the FPS row shows "unavailable" and everything else still works.

## Troubleshooting: "I don't see any FPS change"

In Gaming Mode, start the game, open UltraMax and press **Run diagnostics** (in "Is it working?"). It checks,
live, everything that can make UltraMax do nothing:
- Is the switch on, and was the game detected? Tuning only runs while a game is running.
- Was the mode downgraded? This happens when the safety guardian isn't running or the thermal guard stepped in.
- What does the kernel actually show right now (CPU governor and max clock, GPU clock mode, memory settings)?
- **Is the game capped?** If it sits at 90/60/45/30 FPS with the GPU not fully busy, a frame limit or V-sync is
  holding it there. No tuning can go past a cap. Raise or turn off Steam's frame limit (Quick Access >
  Performance) to see the difference.

Also keep in mind that *Smooth* mode mostly reduces stutter (better 1% lows) rather than raising average FPS.
*Auto* raises FPS mainly in GPU-heavy games running into the 15 W limit, and it needs about 10-20 seconds of
gameplay before it starts shifting power.

From Konsole (Desktop Mode, or while a game runs over SSH):
```bash
~/homebrew/plugins/UltraMax/ultramax status; cat /sys/class/dmi/id/board_name; systemctl is-active ultramax-guardian; cat /sys/devices/system/cpu/cpufreq/policy0/scaling_governor /sys/class/drm/card*/device/power_dpm_force_performance_level 2>/dev/null; tail -n 30 ~/homebrew/logs/UltraMax/crash/errors.log
```

## Troubleshooting: Decky disappeared from the side panel

If the Decky (plug) tab is missing from the Quick Access menu after installing or updating UltraMax, switch
to **Desktop Mode**, open **Konsole** and run these steps.

**1. Turn UltraMax off and restart Decky.** This moves the plugin aside without deleting it.
```bash
sudo mv ~/homebrew/plugins/UltraMax ~/UltraMax-disabled; sudo systemctl stop ultramax-guardian; sudo systemctl restart plugin_loader
```
Then go back to Gaming Mode and check the `...` menu.

**2. If Decky is still missing, reinstall Decky.** This keeps your plugins and settings.
```bash
curl -L https://github.com/SteamDeckHomebrew/decky-installer/releases/latest/download/install_release.sh | sh
```

**3. Collect logs for a bug report.** This saves `decky-debug.txt` to your desktop.
```bash
{ systemctl status plugin_loader --no-pager; echo ----; journalctl -u plugin_loader -b --no-pager | tail -n 300; echo ----; journalctl -u ultramax-guardian -b --no-pager | tail -n 50; echo ----; ls -la ~/homebrew/plugins ~/homebrew/logs/UltraMax/crash 2>&1; tail -n 100 ~/homebrew/logs/UltraMax/crash/errors.log 2>&1; } > ~/Desktop/decky-debug.txt 2>&1
```

**To turn UltraMax back on later** (after updating to a fixed version):
```bash
sudo mv ~/UltraMax-disabled ~/homebrew/plugins/UltraMax; sudo systemctl restart plugin_loader
```
or simply run the install command again. A reboot always returns all tuning to stock.

Why this happens: if Steam's interface crashes several times in a row while plugins load, Decky protects
itself by shutting down until it's restarted. Step 1 removes the trigger and restarts it.

**Built-in protection (v1.1+):** UltraMax now waits until Decky's own startup check has passed before touching
any Steam features. If Steam's interface restarts twice in a row while UltraMax is loading, the next start
uses **safe mode**: the upscaler and Steam hooks are paused, while tuning, safety and stats keep working. The
panel shows a "Safe mode" box with a button to turn it off. Each unclean start is written to the error log.

## Error and crash logs

UltraMax records every warning, error, safety intervention and crash in one folder:
`~/homebrew/logs/UltraMax/crash/`

- `errors.log`: one timestamped line per warning, error or safety event.
- `crash-<date>-<time>.txt`: a full report for each crash, with the error trace, your UltraMax settings and a
  hardware snapshot (temperatures, clocks, power).
- `guardian.log`: everything the independent safety guardian did.

**In Gaming Mode:** open UltraMax in the Quick Access menu and press **Open error & crash logs**. A full-screen
viewer lists the files (newest first, crash reports in orange). Select one to read it. You can also refresh or
clear the logs there.

**In Desktop Mode:** double-click the **UltraMax Logs** icon the installer put on your desktop. It opens the
folder in Dolphin.

If something goes wrong, sending the newest `crash-*.txt` file (plus `errors.log`) is the fastest way to get it
fixed.

## Works in Gaming Mode

UltraMax is built for Gaming Mode: the panel, per-game profiles, Auto mode, the FPS counter (which reads from
Gaming Mode's compositor), the safety layers and the log viewer all run there. The tuning and the guardian
keep running in the background with the menu closed. Desktop Mode is only needed for installing, uninstalling
and browsing the log folder as files.

## Uninstall

In Konsole:
```bash
bash ~/homebrew/plugins/UltraMax/uninstall.sh
```
This reverts every tweak, deletes the plugin and its settings, and restarts Decky. (Or remove it from Decky's
plugin list and reboot: a reboot alone restores all stock values.)

## Command line (optional)

```bash
~/homebrew/plugins/UltraMax/ultramax status
~/homebrew/plugins/UltraMax/ultramax apply smooth   # or: max
~/homebrew/plugins/UltraMax/ultramax revert
```

## Building from source

```bash
npm install
npm run build      # writes dist/index.js
```
`dist/index.js` is committed so the installer works without Node on the Deck.
