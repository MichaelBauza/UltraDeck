# UltraMax for Steam Deck OLED

A Decky Loader plugin that tunes SteamOS for performance while a game runs, and shows
live stats in the Quick Access menu (the `...` button).

- **One switch** turns it on or off. With nothing running, the Deck stays at stock to save battery.
- **Modes:** *Smooth* (memory tuning only) or *Max* (everything below). Set a default, and override it per game.
- **Live stats:** FPS (1 s average, 1% low, frametime), CPU load/clock/temp/governor, GPU load/clock/temp/VRAM,
  APU power and TDP limits, fan RPM, RAM and swap, battery %, draw and time left.
- **Fully reversible:** every change is a runtime kernel setting. Turning UltraMax off, uninstalling, or simply
  rebooting puts the Deck back to stock.

## What it changes (all within stock hardware limits)

| Tweak | Mode | What it does |
|---|---|---|
| Memory tuning | Smooth, Max | `vm.swappiness=1`, transparent hugepages `always`, khugepaged defrag off, `compaction_proactiveness=0`, `page_lock_unfairness=1`, shmem hugepages `advise` |
| CPU performance governor | Max | `performance` governor / EPP, boost on |
| GPU pinned at stock max | Max | Holds the GPU at the driver's own maximum (1600 MHz on the OLED) instead of ramping |
| NMI watchdog off | Max | Removes a periodic kernel interrupt |

**Not included:** overclocking, raising TDP past 15 W, undervolting, `mitigations=off`. Those go past stock limits
or survive reboots, and are left out unless you explicitly decide you want them.

## What to expect (honest version)

The Deck OLED's biggest FPS limit is its fixed 15 W power budget, which no software tweak within stock limits
raises. Realistic results:

- **Stutter / 1% lows:** the most noticeable win, mostly from the memory tuning and the pinned GPU clock.
- **Average FPS:** typically 0–10% in CPU-heavy or clock-ramp-sensitive games; often ~0% in fully GPU-bound ones.
- **Battery:** *Max* mode draws more power and runs warmer. *Smooth* costs almost nothing.
- Pinning the GPU overrides Steam's own "Manual GPU clock" slider while active. In a few power-bound games,
  *Max* can be slightly slower than *Smooth* because the CPU takes budget from the GPU; that's what the per-game
  setting is for.

For bigger gains, combine with Steam's built-in options: a lower resolution plus FSR scaling, or a frame limit
(e.g. 45/90 Hz on the OLED) for steadier frame pacing.

FPS comes from gamescope's per-app frame statistics, which need Gaming Mode on a recent SteamOS (3.7+).
On older builds the FPS row shows "unavailable" and everything else still works.

## Install

You need [Decky Loader](https://decky.xyz) and a sudo password (in Konsole run `passwd` once if you never set one).

1. Switch to Desktop Mode and open **Konsole**.
2. Run:
   ```bash
   curl -fsSL https://raw.githubusercontent.com/MichaelBauza/UltraDeck/main/scripts/install.sh | bash
   ```
   If the repo is private, that download fails. Instead open the repo in the Deck's browser while signed in
   to GitHub, choose **Code > Download ZIP**, then run:
   ```bash
   cd ~/Downloads && unzip -o UltraDeck-main.zip && bash UltraDeck-main/scripts/install.sh UltraDeck-main.zip
   ```
3. Return to Gaming Mode, press `...`, open the Decky (plug) tab and pick **UltraMax**.

The plugin lives in `~/homebrew`, which SteamOS updates don't touch. If an update ever breaks Decky itself,
reinstall Decky and UltraMax comes back with your settings; it re-applies your mode on the next game launch.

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
