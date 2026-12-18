# UltraScale: the UltraMax upscaler

UltraScale makes games render fewer pixels and rebuilds a sharp 1280x800 image,
so a GPU-bound game runs faster. The **Performance** preset is built to give about
**+50% FPS** in GPU-bound games with an image that's as sharp as native on edges
and has no ghosting or smearing.

## How DLSS 5 works, and what can carry over to a Steam Deck

DLSS 5 (NVIDIA, announced March 2026, shipping on RTX 50 series) is a stack of
four layers:

| DLSS layer | What it does | Needs | On the Deck? |
|---|---|---|---|
| 1. Render at lower resolution | Game renders e.g. 50-67% of the pixels | Nothing | **Yes.** Steam's per-game Game Resolution override |
| 2. Super Resolution | Transformer network rebuilds full res from the low-res frame, **motion vectors, depth** and a history buffer | Engine integration + tensor cores | **Partly.** No system-wide motion vectors and no tensor cores, so it uses a spatial reconstruction instead: FSR 1 (EASU edge-adaptive upscale + RCAS sharpening) in gamescope |
| 3. Multi Frame Generation | AI generates up to 5 extra frames per rendered frame | Engine motion vectors + optical flow hardware | **Optional.** lsfg-vk (Lossless Scaling frame gen) estimates motion from the image alone. Off by default (see below) |
| 4. Neural rendering (new in DLSS 5) | A large model re-shades each frame: skin, hair, cloth, lighting | Heavy FP8 tensor compute | **No.** This layer improves looks and **costs** FPS. The Deck's GPU has no tensor cores, and running it would make games slower |

So the FPS part of DLSS is layers 1 to 3, and the Deck can do all three in some
form. The image-quality part (temporal reconstruction, neural re-shading) needs
per-game data and hardware the Deck doesn't have.

**The closest true-DLSS path on a Deck** is per game: games that ship DLSS or FSR 2+
can run FSR 3.1 or XeSS through OptiScaler, which reuses the game's own motion
vectors. UltraMax doesn't do this automatically because it means dropping
third-party DLLs into each game's folder. Use the Decky Framegen plugin for those
games if you want it.

## What UltraScale does

1. **Render fewer pixels.** Sets Steam's per-game Game Resolution (for example
   960x600). If Steam refuses a 16:10 mode it falls back to a 16:9 one.
2. **Rebuild with FSR.** Sets Steam's scaling filter to FSR for that game.
   gamescope runs EASU + RCAS inside the compositing pass it already does, so the
   game gets no extra frame buffer and the cost is about 0.3-0.5 ms a frame.
3. **Exact sharpness.** Steam's FSR slider has only 6 steps. UltraMax writes
   gamescope's own 0-20 sharpness value, picked per preset by the quality sweep
   below, and keeps it applied. If you move Steam's slider yourself, it leaves
   your value alone.
4. **Learn per game.** Each session's FPS, 1% low, GPU load and VRAM are recorded
   per preset (and at native as a baseline), so the panel shows the **measured**
   gain on your Deck. The **Target FPS** mode picks the sharpest preset that holds
   your target: after each session it steps one level faster if you missed the
   target while GPU-bound, or one level sharper if you held it with the GPU under
   70%. It won't drop resolution for a CPU-bound game, since that wouldn't help.
5. **Exact revert.** The first time a game is changed, Steam's original settings
   for it (resolution, filter, sharpness, half-rate shading, per-game profile) are
   saved. Turning the upscaler off, or "Revert everything to stock", puts them back.

Render resolution changes need a game restart. Filter and sharpness apply right away.

## Presets

| Preset | Render res | Pixels | gamescope sharpness | Expected FPS gain (GPU-bound, estimate) |
|---|---|---|---|---|
| Quality | 1152x720 | 81% | 6 (0.6 stops) | +13% to +17% |
| Balanced | 1024x640 | 64% | 4 (0.4 stops) | +31% to +41% |
| **Performance** | **960x600** | **56%** | **3 (0.3 stops)** | **+41% to +55%** |
| Ultra Performance | 800x500 | 39% | 1 (0.1 stops) | +70% to +101% |
| Target FPS | picks one of the above per game | | | |

Optional, per game: **Half-rate shading** (Steam's variable-rate shading, about
+10-20% more in shader-heavy games, blurs fine textures) and **frame generation**
(lsfg-vk, roughly 2x shown frames, adds latency and some ghosting around fast
motion). Both are off in every preset because the goal was no visible artifacts.

### Where the gain estimates come from

They're a model, not a measurement. A GPU-bound frame is split into a part that
scales with pixel count and a fixed part (geometry, draw submission, fixed-res
passes), which is about 15-30% of a frame in typical Deck games. FSR adds 0.4 ms.
At a 40 FPS base, 960x600 gives 1 / (0.15..0.30 + 0.70..0.85 x 0.5625) + FSR cost,
which is +41% to +55%.

- **CPU-bound games gain little or nothing.** Lower resolution only takes GPU load away.
- **The Deck shares about 15 W between CPU and GPU.** A lighter GPU load can give the
  CPU more power, so UltraMax Auto mode and UltraScale help each other.
- The measured numbers in the panel are the real result for each game.

## The quality sweep (how the presets were tuned)

`tools/quality_sweep.py` renders procedural game-like frames (perspective
checkerboard floor, thin "foliage" lines, wires, hard-edged objects, HUD text)
directly at each internal resolution with 3x supersampling. It upscales them with
an EASU proxy (Lanczos-2 with EASU's local 2x2 de-ringing clamp) plus an exact port
of FidelityFX RCAS, and compares each one to the same scene rendered natively at 1280x800.

- **SSIM**: structural similarity to native (1.0 = identical)
- **Sharpness ratio**: edge energy versus native (1.0 = as sharp as native, above 1 = oversharpened)
- **Halo**: overshoot past the native local min/max, a ringing measure (lower is better)

Results for 2 scenes:

| Render res | Linear SSIM / sharpness | FSR at chosen sharpness: SSIM / sharpness / halo | FSR at max sharpness (0): sharpness / halo |
|---|---|---|---|
| 1152x720 | 0.956 / 0.84 | 0.965 / 1.00 / 1.1e-3 (0.6 stops) | 1.12 / 2.8e-3 |
| 1024x640 | 0.946 / 0.81 | 0.956 / 0.99 / 1.3e-3 (0.4) | 1.09 / 2.6e-3 |
| 960x600 | 0.943 / 0.80 | 0.954 / 0.99 / 1.4e-3 (0.3) | 1.07 / 2.5e-3 |
| 800x500 | 0.923 / 0.74 | 0.935 / 0.96 / 1.9e-3 (0.1) | 1.00 / 2.4e-3 |

Takeaways:

1. FSR beats plain linear scaling at every resolution: higher SSIM, and edges stay
   at native sharpness (about 1.0) where linear loses 16-26% of edge energy.
2. **960x600 with FSR has the same SSIM as 1024x640 with linear scaling** and is much
   sharper. That's why the +50% preset is usable.
3. Maximum sharpness (Steam's default slider position) oversharpens by 7-12% and
   doubles halos at the upper resolutions. The tuned values reach native sharpness
   with half the halo.
4. Sharpening can't bring back detail that was never rendered. Below 800x500, small
   text and thin lines break up, so that's the lowest preset.

Limits of the sweep: EASU is approximated (the real EASU adapts its kernel to edge
direction, so it should do at least as well on edges). The scenes are synthetic.
Real games add their own TAA blur or aliasing. Re-run it with
`python3 tools/quality_sweep.py --scenes 3 --out results.csv`.

## Frame generation (Lossless Scaling way, via lsfg-vk)

**How Lossless Scaling works:** it never sees game data. It takes the last
two finished frames, estimates per-pixel motion with an optical-flow network
(run at `flow scale` x the frame size), then warps and blends the two frames to
make 1-3 frames in between. Because it has to wait for the next real frame,
it adds about one real frame of delay, and anything the flow guesses wrong
(HUD over moving scenery, fast thin edges, things appearing from behind
others) can shimmer.

**On the Deck:** lsfg-vk is a Vulkan layer that runs Lossless Scaling's frame
generation inside the game. It loads the shaders from your own copy of
Lossless Scaling (paid, on Steam), so UltraMax can't include it. UltraMax's
**Frame generation** section:

- detects the lsfg-vk layer and the Lossless Scaling files (all Steam libraries, SD card included), and lists what's missing
- per game: on/off, multiplier 2x/3x/4x, flow scale 50-100%, performance mode
- writes its own `[[profile]]` entries, matched to the game's .exe found from
  the running process, in a marked block at the end of
  `~/.config/lsfg-vk/conf.toml`. Your own profiles are left alone. Multiplier,
  flow scale and performance mode change live. On/off applies at the next launch.
- if the Decky LSFG-VK plugin is installed, it owns that file, so UltraMax only shows status
- "Revert everything to stock" and uninstalling remove UltraMax's block

**Expected:** at 2x, the frame rate you see goes up about 1.7-1.9x, because
generating frames takes some GPU time from the game. Controls respond at the
real frame rate plus about one frame. Best practice: cap the game at half the
refresh rate (45 at 90 Hz) so generated frames are evenly paced. If a game
has its own frame generation (FSR 3 FG, DLSS FG), that uses real motion
vectors and usually looks cleaner.

## Cost and memory

- **GPU**: FSR runs inside gamescope's composite pass, about 0.3-0.5 ms at 1280x800.
- **VRAM**: falls. The game's render targets shrink with resolution, which is
  about 44% fewer bytes for color, depth and G-buffer at 960x600.
- **Plugin**: one async task samples FPS, GPU and VRAM once a second while a game runs
  and the upscaler is on. It keeps a running mean per preset (a few numbers per game)
  plus at most the last 30 minutes of FPS samples for the Target-FPS step.
  X11 is checked every 5 s.

## Files

- `py_modules/ultramax/upscale.py`: presets, gain model, per-game store, session recorder, Target-FPS step
- `py_modules/ultramax/gamescope_x11.py`: reads and writes gamescope's scaler properties (ctypes libX11)
- `src/steamperf.ts`: Steam per-game perf settings (protobuf encode and decode) and game-resolution override
- `src/upscaler.tsx`: sync logic and the Upscaler panel
- `tools/quality_sweep.py`: the offline quality sweep
- `tests/test_upscale.py`: unit tests (`python3 -m unittest discover -s tests`)

## If FPS goes down instead of up

That means the game is still rendering at 1280x800, so you pay for the
upscaling pass without the speed-up. The panel's **Game really renders at** row
reads the game's own window size, so you can check this directly.

- Since v1.3.2, UltraMax turns on Steam's per-game switch **Set resolution for
  internal and external display**. Without it, Steam applies Game Resolution
  only when the Deck is docked. This was the cause of the first real-Deck report
  (40 FPS off, 37 on).
- Restart the game after any preset change, because the resolution is set when
  the game launches.
- If Steam offers 960x600 but the game still renders at 1280x800, the game picks
  its own size. In its graphics settings, set Display mode to Borderless or
  Windowed fullscreen and Resolution to 960x600 (or the closest option), then
  restart. If the game has a render-scale slider, about 75% does the same job.

### If the game was already set to a low resolution

UltraScale works by cutting pixels. If a game's own menu is already at 960x600,
the Performance preset changes nothing. Use the game's built-in temporal
upscaler (FSR 2/3, XeSS) at 1280x800 output instead, and set UltraScale to Off
for that game. A built-in upscaler uses the game's motion vectors, which is the
closest thing to DLSS on the Deck. Built-in frame generation is the remaining
big step, at the cost of some latency.

Since v1.3.4, the panel works this out from its own measurements. Once it has
3 minutes each of native and the active preset, it tells you whether UltraScale
helps, does nothing, or is slower, and recommends the game's own upscaler when
it does nothing. Native minutes are recorded even with the upscaler switched
off for games that have UltraScale history. Use **Reset measurements** after
changing the game's own graphics settings. Real example: RoadCraft was already
at 960x600 in-game, UltraScale measured no change, and the game's FSR 3 took
it from 40 to 53 FPS.

### If "Game really renders at" shows unknown

Tap **Run diagnostics**. The "gamescope X11 probe" line lists the libX11 path,
the X sockets visible to the plugin, the Xauthority files found, and for each
display whether it opened, its size, gamescope atoms and the game ids it can see.

## Not yet verified on hardware

- That Steam accepts 1152x720, 1024x640, 960x600 and 800x500 as Game Resolution
  values. If it doesn't, the 16:9 fallbacks are used and the panel shows which
  resolution stuck.
- How Steam's 0-5 FSR slider maps to gamescope's 0-20. UltraMax overwrites it
  with the exact value either way, and the panel shows the live value.
- The per-game perf-settings protobuf fields come from Steam's published
  `webui/common.proto` and match what other Decky plugins send.
