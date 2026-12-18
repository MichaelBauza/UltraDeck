"""Frame generation through lsfg-vk (Lossless Scaling's frame generation on Linux).

How it works
------------
Lossless Scaling Frame Generation (LSFG) is game-agnostic: it never sees the
game's motion vectors or depth. It takes the last two finished frames, runs
an optical-flow network on them (at `flow_scale` x the frame size) to guess
per-pixel motion, then warps and blends them to synthesize 1-3 in-between
frames. lsfg-vk is a Vulkan layer that does this inside the game's swapchain
on Linux, using the shaders from the user's own copy of Lossless Scaling
(paid, on Steam). UltraMax doesn't ship any of it. It only configures it.

What UltraMax manages
---------------------
lsfg-vk reads ~/.config/lsfg-vk/conf.toml (version 2): a [global] table and
[[profile]] tables matched to a process by `active_in` (exe or process name).
`multiplier`, `flow_scale` and `performance_mode` hot-reload while the game
runs. UltraMax keeps its own profiles in a marked block at the end of the
file and never touches anything outside it. If the Decky LSFG-VK plugin is
installed it owns that file, so UltraMax only shows status and doesn't write.
"""

import glob
import os
import re

def _user_home():
    try:
        import decky  # provided by Decky Loader at runtime

        h = getattr(decky, "DECKY_USER_HOME", None)
        if h:
            return h
    except ImportError:
        pass
    return "/home/deck"


HOME = _user_home()
DECK_UID = 1000
CONF = os.path.join(HOME, ".config", "lsfg-vk", "conf.toml")
BEGIN = "# >>> UltraMax managed profiles (edited by the UltraMax plugin) >>>"
END = "# <<< UltraMax managed profiles <<<"

MULTIPLIERS = [2, 3, 4]
FLOW_SCALES = [0.5, 0.6, 0.7, 0.8, 0.9, 1.0]

# Wine/Proton/Steam helper executables that are never the game itself
_NOT_GAME = {
    "steam.exe", "explorer.exe", "services.exe", "winedevice.exe", "plugplay.exe", "rpcss.exe", "svchost.exe",
    "tabtip.exe", "conhost.exe", "start.exe", "rundll32.exe", "wineboot.exe", "winemenubuilder.exe",
    "steamerrorreporter.exe", "steamwebhelper.exe", "crashreportclient.exe", "unitycrashhandler64.exe",
    "easyanticheat_launcher.exe", "start_protected_game.exe", "eosoverlayrenderer-win64-shipping.exe",
}
_NATIVE_SKIP = {"reaper", "pressure-vessel-wrap", "pv-bwrap", "srt-bwrap", "steam", "bash", "sh", "python3",
                "wineserver", "wine64-preload", "wine-preloader", "wine64", "steam-runtime-launcher-service"}


# ------------------------------------------------------------ detection


def _steam_libraries():
    libs = [os.path.join(HOME, ".local/share/Steam")]
    vdf = os.path.join(HOME, ".local/share/Steam/steamapps/libraryfolders.vdf")
    try:
        with open(vdf, errors="replace") as f:
            libs += re.findall(r'"path"\s+"([^"]+)"', f.read())
    except OSError:
        pass
    seen, out = set(), []
    for p in libs:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def find_dll():
    for lib in _steam_libraries():
        for name in ("Lossless.dll", "lsfg-vk.dll"):
            p = os.path.join(lib, "steamapps/common/Lossless Scaling", name)
            if os.path.isfile(p):
                return p
    return None


LAYER_DIRS = [
    "{home}/.local/share/vulkan/implicit_layer.d",
    "/usr/share/vulkan/implicit_layer.d",
    "/etc/vulkan/implicit_layer.d",
    "/usr/local/share/vulkan/implicit_layer.d",
    "{home}/.local/share/vulkan/explicit_layer.d",
]
CHECKED = []  # paths looked at by the last detection, for diagnostics


def _is_lsfg_layer(path):
    name = os.path.basename(path).lower()
    if "lsfg" in name or name.startswith("vklayer_ls_"):
        return True
    try:
        with open(path, errors="replace") as f:
            body = f.read(65536).lower()
    except OSError:
        return False
    return "lsfg" in body or "vk_layer_ls_frame_generation" in body


def find_layer():
    """The lsfg-vk Vulkan layer manifest. Matches by file name or content, so
    both lsfg-vk 2.x (VkLayer_LSFGVK_frame_generation.json) and the 1.x name
    (VkLayer_LS_frame_generation.json) are found."""
    del CHECKED[:]
    for d in LAYER_DIRS:
        d = d.format(home=HOME)
        CHECKED.append(d)
        for p in sorted(glob.glob(os.path.join(d, "*.json"))):
            if _is_lsfg_layer(p):
                return p
    return None


def decky_lsfg_plugin():
    """Name of an installed Decky plugin that manages lsfg-vk, if any."""
    for d in sorted(glob.glob(f"{HOME}/homebrew/plugins/*")):
        base = os.path.basename(d)
        if "lsfg" in base.lower() or "lossless" in base.lower():
            return base
        try:
            with open(os.path.join(d, "plugin.json")) as f:
                meta = f.read().lower()
        except OSError:
            continue
        if '"lsfg' in meta or "lsfg-vk" in meta or "lossless scaling" in meta:
            return base
    return None


def conf_version(text):
    m = re.search(r"^\s*version\s*=\s*(\d+)", text or "", re.M)
    return int(m.group(1)) if m else None


def status():
    layer, dll, plugin = find_layer(), find_dll(), decky_lsfg_plugin()
    steps = []
    if not dll:
        steps.append("Buy and install Lossless Scaling on Steam (it doesn't need to run, lsfg-vk reads its files).")
    if not layer:
        steps.append("Install lsfg-vk: easiest is the Decky LSFG-VK plugin from the Decky store, or the official "
                     "installer at lsfg-vk.dev.")
    return {
        "layer": layer,
        "dll": dll,
        "decky_plugin": plugin,
        "ready": bool(layer and dll),
        "managed_here": bool(layer and dll and not plugin),
        "steps": steps,
        "conf": CONF if os.path.exists(CONF) else None,
        "checked": list(CHECKED) + [os.path.join(lib, "steamapps/common/Lossless Scaling") for lib in _steam_libraries()],
    }


def find_game_exe(app_id):
    """Best guess at the running game's executable name, from /proc."""
    app_id = str(int(app_id or 0))
    if app_id == "0":
        return None
    best = None  # (rss, name)
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                env = f.read()
            if (b"SteamGameId=" + app_id.encode() + b"\0") not in env and (
                    b"SteamAppId=" + app_id.encode() + b"\0") not in env:
                continue
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
            with open(f"/proc/{pid}/statm") as f:
                rss = int(f.read().split()[1])
        except (OSError, ValueError, IndexError):
            continue
        name = None
        for a in args:
            base = re.split(r"[\\/]", a)[-1]
            if base.lower().endswith(".exe"):
                name = base
                break
        if name is None:
            try:
                base = os.path.basename(os.readlink(f"/proc/{pid}/exe"))
            except OSError:
                continue
            if base in _NATIVE_SKIP or base.startswith("wine") or base.startswith("python"):
                continue
            name = base
        if name.lower() in _NOT_GAME:
            continue
        if not best or rss > best[0]:
            best = (rss, name)
    return best[1] if best else None


# ------------------------------------------------------------ config file


def _q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_block(games, version=2):
    """games: {appid: {"exe", "multiplier", "flow_scale", "performance_mode", "name"}} (enabled only).
    lsfg-vk 2.x uses [[profile]] + active_in; 1.x uses [[game]] + exe."""
    lines = [BEGIN]
    for app, g in sorted(games.items()):
        if not g.get("exe"):
            continue
        if version == 1:
            lines += ["", "[[game]]", f"exe = {_q(g['exe'])}"]
        else:
            lines += [
                "",
                "[[profile]]",
                f"name = {_q('UltraMax ' + str(app) + (' ' + g['name'] if g.get('name') else ''))}",
                f"active_in = [ {_q(g['exe'])} ]",
            ]
        lines += [
            f"multiplier = {int(g.get('multiplier', 2))}",
            f"flow_scale = {float(g.get('flow_scale', 0.8)):.2f}",
            f"performance_mode = {'true' if g.get('performance_mode', True) else 'false'}",
        ]
    lines.append(END)
    return "\n".join(lines) + "\n"


def merge_conf(existing, block, dll=None):
    """Replace UltraMax's block in `existing` (or append it). Creates a minimal
    valid file when there's none. Pure function, unit-tested."""
    text = existing or ""
    if BEGIN in text and END in text:
        a = text.index(BEGIN)
        b = text.index(END) + len(END)
        text = (text[:a].rstrip("\n") + "\n\n" if text[:a].strip() else "") + text[b:].lstrip("\n")
    if not text.strip():
        text = "version = 2\n\n[global]\nallow_fp16 = true\n"
        if dll:
            text += f"dll = {_q(dll)}\n"
    return text.rstrip("\n") + "\n\n" + block


def write_profiles(games):
    """Write UltraMax's profiles. Returns (ok, message)."""
    st = status()
    if st["decky_plugin"]:
        return False, f"lsfg-vk settings are managed by the {st['decky_plugin']} plugin; change them there."
    if not st["ready"]:
        return False, "lsfg-vk or Lossless Scaling isn't installed yet."
    try:
        with open(CONF) as f:
            existing = f.read()
    except OSError:
        existing = ""
    version = conf_version(existing) or 2
    new = merge_conf(existing, render_block(games, version), st["dll"])
    os.makedirs(os.path.dirname(CONF), exist_ok=True)
    tmp = CONF + ".ultramax.tmp"
    with open(tmp, "w") as f:
        f.write(new)
    try:
        os.chown(tmp, DECK_UID, DECK_UID)
        os.chown(os.path.dirname(CONF), DECK_UID, DECK_UID)
    except OSError:
        pass
    os.replace(tmp, CONF)
    return True, ""


def remove_profiles():
    """Take UltraMax's block out of the config (uninstall / revert)."""
    try:
        with open(CONF) as f:
            text = f.read()
    except OSError:
        return
    if BEGIN not in text:
        return
    a, b = text.index(BEGIN), text.index(END) + len(END)
    tmp = CONF + ".ultramax.tmp"
    with open(tmp, "w") as f:
        f.write(text[:a].rstrip("\n") + "\n" + text[b:].lstrip("\n"))
    try:
        os.chown(tmp, DECK_UID, DECK_UID)
    except OSError:
        pass
    os.replace(tmp, CONF)
