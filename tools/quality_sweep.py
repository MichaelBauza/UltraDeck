#!/usr/bin/env python3
"""Offline image-quality sweep for UltraMax upscaler presets.

Renders procedural "game frames" directly at each candidate internal
resolution (supersampled, like a game with good AA), upscales them to the
Deck's 1280x800 panel the way gamescope does (EASU-style edge-adaptive
Lanczos-2 + RCAS sharpening), and compares against the same scene rendered
natively at 1280x800.

This is a CPU proxy: EASU is approximated by a separable Lanczos-2 (EASU was
designed to approximate Lanczos-2 with edge-direction adaptation, so on
edges the real thing is at least as good). RCAS is a direct port of the
FidelityFX FSR1 RCAS formula, including gamescope's sharpness mapping
(gamescope sharpness 0..20 -> RCAS stops = value / 10, 0 = sharpest).

Usage:  python3 tools/quality_sweep.py [--out results.csv]
Needs:  numpy, pillow, scikit-image
"""

import argparse
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from skimage.metrics import structural_similarity as ssim

NATIVE = (1280, 800)
SS = 3  # supersampling factor for "rendering"
CANDIDATES = [(1280, 800), (1152, 720), (1024, 640), (960, 600), (896, 560), (800, 500), (640, 400)]
SHARPNESS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.6, 0.8, 1.0, 1.4, 2.0]  # RCAS stops (0 = sharpest)

# ------------------------------------------------------------- scene


def render_scene(seed, w, h):
    """Draw a resolution-independent scene at w*SS x h*SS, box-filter to w x h."""
    rng = np.random.default_rng(seed)
    W, H = w * SS, h * SS
    sx, sy = W / 1280.0, H / 800.0
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    # sky gradient
    top, bot = rng.integers(40, 200, 3), rng.integers(100, 255, 3)
    for y in range(int(H * 0.45)):
        t = y / (H * 0.45)
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bot)))
    # perspective checker floor
    hy = H * 0.45
    c1, c2 = tuple(rng.integers(0, 120, 3).tolist()), tuple(rng.integers(130, 255, 3).tolist())
    rows = 28
    for r in range(rows):
        z0, z1 = 1 + r * 0.6, 1 + (r + 1) * 0.6
        y0, y1 = hy + (H - hy) / z1, hy + (H - hy) / z0
        for c in range(-24, 24):
            x0a, x1a = W / 2 + c * 120 * sx / z0, W / 2 + (c + 1) * 120 * sx / z0
            x0b, x1b = W / 2 + c * 120 * sx / z1, W / 2 + (c + 1) * 120 * sx / z1
            d.polygon([(x0b, y0), (x1b, y0), (x1a, y1), (x0a, y1)], fill=c1 if (r + c) % 2 else c2)
    # "foliage": many thin lines (the classic aliasing / upscaling stress case)
    for _ in range(140):
        x = rng.uniform(0, 1280) * sx
        y = rng.uniform(260, 800) * sy
        ang = rng.uniform(-1.2, 1.2) - math.pi / 2
        ln = rng.uniform(20, 90) * sy
        col = tuple(rng.integers(20, 160, 3).tolist())
        d.line([(x, y), (x + math.cos(ang) * ln, y + math.sin(ang) * ln)], fill=col, width=max(1, int(1.5 * sx)))
    # solid objects with hard edges
    for _ in range(14):
        cx, cy, r = rng.uniform(0, 1280) * sx, rng.uniform(200, 760) * sy, rng.uniform(15, 70) * sx
        col = tuple(rng.integers(0, 255, 3).tolist())
        if rng.random() < 0.5:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col, outline=(0, 0, 0), width=max(1, int(2 * sx)))
        else:
            d.rectangle([cx - r, cy - r * 0.6, cx + r, cy + r * 0.6], fill=col)
    # wires / fences
    for _ in range(6):
        y = rng.uniform(80, 420) * sy
        d.line([(0, y), (W, y + rng.uniform(-80, 80) * sy)], fill=(15, 15, 15), width=max(1, int(1 * sx)))
    # HUD-ish text (gamescope upscales the whole frame, HUD included)
    try:
        font = ImageFont.load_default(size=int(18 * sy))
        small = ImageFont.load_default(size=int(12 * sy))
    except TypeError:
        font = small = ImageFont.load_default()
    d.text((20 * sx, 20 * sy), "HP 87/100  AMMO 24  OBJECTIVE: reach the tower", fill=(255, 255, 255), font=font)
    d.text((20 * sx, 760 * sy), "Press (A) to interact - small subtitle text for legibility test", fill=(240, 240, 200), font=small)
    a = np.asarray(img, dtype=np.float32).reshape(h, SS, w, SS, 3).mean(axis=(1, 3))
    return a / 255.0


# ------------------------------------------------------------- scalers


def _lanczos2(x):
    x = np.abs(x)
    out = np.where(x < 1e-6, 1.0, 2 * np.sin(np.pi * x) * np.sin(np.pi * x / 2) / (np.pi**2 * x**2 + 1e-12))
    return np.where(x < 2, out, 0.0)


def _resize_axis(a, n_out, axis):
    n_in = a.shape[axis]
    pos = (np.arange(n_out) + 0.5) * n_in / n_out - 0.5
    base = np.floor(pos).astype(int)
    out = 0
    wsum = 0
    for k in range(-1, 3):
        idx = np.clip(base + k, 0, n_in - 1)
        wk = _lanczos2(pos - (base + k))
        shape = [1] * a.ndim
        shape[axis] = n_out
        wk = wk.reshape(shape)
        out = out + np.take(a, idx, axis=axis) * wk
        wsum = wsum + wk
    return out / wsum


def easu_proxy(a, w, h):
    from scipy.ndimage import maximum_filter, minimum_filter

    out = _resize_axis(_resize_axis(a, h, 0), w, 1)
    # EASU clamps each output to the min/max of the nearest 2x2 input texels
    # (its de-ringing step). Model it with a 2x2 min/max in input space,
    # sampled at each output pixel's source position.
    hi = maximum_filter(a, size=(2, 2, 1))
    lo = minimum_filter(a, size=(2, 2, 1))
    ys = np.clip(((np.arange(h) + 0.5) * a.shape[0] / h + 0.5).astype(int), 0, a.shape[0] - 1)
    xs = np.clip(((np.arange(w) + 0.5) * a.shape[1] / w + 0.5).astype(int), 0, a.shape[1] - 1)
    return np.clip(out, lo[ys][:, xs], hi[ys][:, xs])


def bilinear(a, w, h):
    return np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR), dtype=np.float32) / 255


def rcas(a, stops):
    """FidelityFX FSR1 RCAS (without the optional denoise)."""
    p = np.pad(a, ((1, 1), (1, 1), (0, 0)), mode="edge")
    b, d, e, f, hh = p[:-2, 1:-1], p[1:-1, :-2], p[1:-1, 1:-1], p[1:-1, 2:], p[2:, 1:-1]
    mn4 = np.minimum(np.minimum(b, d), np.minimum(f, hh))
    mx4 = np.maximum(np.maximum(b, d), np.maximum(f, hh))
    hit_min = mn4 / (4.0 * mx4 + 1e-6)
    hit_max = (1.0 - mx4) / (4.0 * mn4 - 4.0 - 1e-6)
    lobe_rgb = np.maximum(-hit_min, hit_max)
    lobe = np.max(lobe_rgb, axis=2, keepdims=True)
    lobe = np.maximum(-0.1875, np.minimum(lobe, 0.0)) * (2.0 ** -stops)
    out = (lobe * (b + d + f + hh) + e) / (4.0 * lobe + 1.0)
    return np.clip(out, 0, 1)


# ------------------------------------------------------------- metrics


def grad_energy(a):
    g = a.mean(axis=2)
    return float(np.mean(np.abs(np.diff(g, axis=0))) + np.mean(np.abs(np.diff(g, axis=1))))


def overshoot(a, ref):
    """Mean of positive halo above the reference's local max (ringing proxy)."""
    from scipy.ndimage import maximum_filter, minimum_filter

    mx = maximum_filter(ref, size=(3, 3, 1))
    mn = minimum_filter(ref, size=(3, 3, 1))
    return float(np.mean(np.maximum(a - mx, 0) + np.maximum(mn - a, 0)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    ap.add_argument("--scenes", type=int, default=3)
    ap.add_argument("--res", default="", help="comma list like 1024x640,960x600 (default: all)")
    args = ap.parse_args()
    cands = [tuple(map(int, r.split("x"))) for r in args.res.split(",")] if args.res else CANDIDATES
    rows = []
    natives = {s: render_scene(s, *NATIVE) for s in range(args.scenes)}
    for (w, h) in cands:
        px = (w * h) / (NATIVE[0] * NATIVE[1])
        lows = {s: render_scene(s, w, h) for s in range(args.scenes)}
        methods = [("linear", None)] + [("fsr", s) for s in SHARPNESS]
        for name, stops in methods:
            sv, ge, ov = [], [], []
            for s, ref in natives.items():
                up = bilinear(lows[s], *NATIVE) if name == "linear" else rcas(easu_proxy(lows[s], *NATIVE), stops)
                sv.append(ssim(ref, up, channel_axis=2, data_range=1.0))
                ge.append(grad_energy(up) / grad_energy(ref))
                ov.append(overshoot(up, ref))
            rows.append((w, h, px, name, "" if stops is None else stops, np.mean(sv), np.mean(ge), np.mean(ov)))
            print(f"{w}x{h} px={px:.2f} {name:6} stops={'' if stops is None else stops:<4} "
                  f"SSIM={np.mean(sv):.4f} sharp={np.mean(ge):.3f} halo={np.mean(ov)*1000:.2f}e-3", flush=True)
    if args.out:
        with open(args.out, "w") as fh:
            fh.write("w,h,pixel_ratio,filter,rcas_stops,ssim,sharpness_ratio,halo\n")
            for r in rows:
                fh.write(",".join(str(round(x, 5)) if isinstance(x, float) else str(x) for x in r) + "\n")


if __name__ == "__main__":
    main()
