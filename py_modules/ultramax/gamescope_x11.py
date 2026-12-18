"""Read/write gamescope's control properties on the Xwayland root window.

Steam drives gamescope's scaler through X11 root-window properties such as
GAMESCOPE_NEW_SCALING_FILTER and GAMESCOPE_FSR_SHARPNESS. UltraMax reads them
to confirm what is really active, and writes GAMESCOPE_FSR_SHARPNESS to get
finer sharpness steps than Steam's 0-5 slider (gamescope takes 0-20, where
value/10 = RCAS "stops" of attenuation, 0 = sharpest).

Pure ctypes against libX11 (already on SteamOS), no extra packages. Every call
is best-effort: if no display can be opened it returns None / False.
"""

import ctypes
import ctypes.util
import glob
import os

XA_CARDINAL = 6
PROP_MODE_REPLACE = 0

FILTERS = ("linear", "nearest", "fsr", "nis", "pixel")  # gamescope GamescopeUpscaleFilter order


class _X11:
    def __init__(self):
        name = ctypes.util.find_library("X11") or "libX11.so.6"
        x = ctypes.CDLL(name)
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XDefaultRootWindow.restype = ctypes.c_ulong
        x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x.XInternAtom.restype = ctypes.c_ulong
        x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x.XGetWindowProperty.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long, ctypes.c_long, ctypes.c_int,
            ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_void_p),
        ]
        x.XChangeProperty.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
            ctypes.c_void_p, ctypes.c_int,
        ]
        x.XFree.argtypes = [ctypes.c_void_p]
        x.XFlush.argtypes = [ctypes.c_void_p]
        x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        self.x = x


_lib = None


def _x():
    global _lib
    if _lib is None:
        _lib = _X11()
    return _lib.x


def _candidate_displays():
    found = sorted(":" + os.path.basename(p)[1:] for p in glob.glob("/tmp/.X11-unix/X*"))
    return found or [":0"]


_working = None  # (display, xauthority) that worked last time


def _auth_candidates():
    """Xauthority files gamescope's Xwayland may require. In Gaming Mode the
    cookie usually lives in /run/user/1000/xauth_*, not ~/.Xauthority, and the
    plugin runs as root, so borrow it from the session's own processes."""
    seen = []

    def add(p):
        if p and p not in seen and os.path.isfile(p):
            seen.append(p)

    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/comm") as f:
                comm = f.read().strip()
            if comm not in ("steam", "steamwebhelper", "gamescope", "gamescope-wl", "Xwayland", "gamescope-session"):
                continue
            with open(f"/proc/{pid}/environ", "rb") as f:
                for kv in f.read().split(b"\0"):
                    if kv.startswith(b"XAUTHORITY="):
                        add(kv.split(b"=", 1)[1].decode(errors="replace"))
        except OSError:
            continue
    for p in sorted(glob.glob("/run/user/*/xauth_*")) + ["/home/deck/.Xauthority"]:
        add(p)
    return seen + [None]


def _open():
    """Open the gamescope Xwayland that carries the control atoms."""
    global _working
    x = _x()
    tries = []
    if _working:
        tries.append(_working)
    auths = _auth_candidates()
    tries += [(disp, auth) for auth in auths for disp in _candidate_displays()]
    for disp, auth in tries:
        if auth:
            os.environ["XAUTHORITY"] = auth
        else:
            os.environ.pop("XAUTHORITY", None)
        d = x.XOpenDisplay(disp.encode())
        if not d:
            continue
        root = x.XDefaultRootWindow(d)
        if _get(d, root, "GAMESCOPE_FOCUSED_APP") is not None or _get(d, root, "GAMESCOPE_NEW_SCALING_FILTER") is not None:
            _working = (disp, auth)
            return d, root
        x.XCloseDisplay(d)
    _working = None
    return None, None


def _get(d, root, name):
    x = _x()
    atom = x.XInternAtom(d, name.encode(), 1)
    if not atom:
        return None
    t, fmt, n, after = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong()
    data = ctypes.c_void_p()
    rc = x.XGetWindowProperty(d, root, atom, 0, 1, 0, XA_CARDINAL, ctypes.byref(t), ctypes.byref(fmt),
                              ctypes.byref(n), ctypes.byref(after), ctypes.byref(data))
    try:
        if rc != 0 or not data.value or n.value < 1 or fmt.value != 32:
            return None
        # format-32 properties are returned as C longs
        return int(ctypes.cast(data, ctypes.POINTER(ctypes.c_long))[0]) & 0xFFFFFFFF
    finally:
        if data.value:
            x.XFree(data)


def read_scaler():
    """{'filter': 'fsr', 'sharpness': 3, 'focused_app': 1234} or None if gamescope isn't reachable."""
    try:
        d, root = _open()
    except OSError:
        return None
    if not d:
        return None
    x = _x()
    try:
        filt = _get(d, root, "GAMESCOPE_NEW_SCALING_FILTER")
        sharp = _get(d, root, "GAMESCOPE_FSR_SHARPNESS")
        app = _get(d, root, "GAMESCOPE_FOCUSED_APP")
        return {
            "filter": FILTERS[filt] if filt is not None and filt < len(FILTERS) else None,
            "sharpness": sharp,
            "focused_app": app,
        }
    finally:
        x.XCloseDisplay(d)


def write_sharpness(value):
    """Set gamescope's sharpness (0..20, 0 = sharpest). Returns True on success."""
    value = max(0, min(20, int(value)))
    try:
        d, root = _open()
    except OSError:
        return False
    if not d:
        return False
    x = _x()
    try:
        atom = x.XInternAtom(d, b"GAMESCOPE_FSR_SHARPNESS", 0)
        buf = (ctypes.c_long * 1)(value)
        x.XChangeProperty(d, root, atom, XA_CARDINAL, 32, PROP_MODE_REPLACE, buf, 1)
        x.XFlush(d)
        return True
    finally:
        x.XCloseDisplay(d)


# ------------------------------------------------------------ render-size check
#
# Steam's Game Resolution override works by sizing the game's Xwayland output.
# Reading the game's own window (tagged STEAM_GAME=<appid>) and its display's
# root size tells us what the game really renders at, so the panel can say
# "the game is still at 1280x800" instead of trusting Steam's setting.


def _setup_tree(x):
    if getattr(x, "_um_tree", False):
        return
    x.XQueryTree.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)), ctypes.POINTER(ctypes.c_uint),
    ]
    x.XGetGeometry.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint),
        ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint),
    ]
    x._um_tree = True


def _children(x, d, w):
    root, parent = ctypes.c_ulong(), ctypes.c_ulong()
    kids = ctypes.POINTER(ctypes.c_ulong)()
    n = ctypes.c_uint()
    if not x.XQueryTree(d, w, ctypes.byref(root), ctypes.byref(parent), ctypes.byref(kids), ctypes.byref(n)):
        return []
    try:
        return [kids[i] for i in range(n.value)]
    finally:
        if kids:
            x.XFree(kids)


def _size(x, d, w):
    r = ctypes.c_ulong()
    xx, yy = ctypes.c_int(), ctypes.c_int()
    wd, ht, bw, dp = ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint()
    if not x.XGetGeometry(d, w, ctypes.byref(r), ctypes.byref(xx), ctypes.byref(yy), ctypes.byref(wd),
                          ctypes.byref(ht), ctypes.byref(bw), ctypes.byref(dp)):
        return None
    return wd.value, ht.value


def game_render_size(app_id):
    """{'window': (w, h), 'output': (w, h), 'display': ':1'} for the game's
    biggest STEAM_GAME-tagged window, or None if it can't be found."""
    app_id = int(app_id or 0)
    if not app_id:
        return None
    try:
        x = _x()
    except OSError:
        return None
    _setup_tree(x)
    best = None
    auths = _auth_candidates()
    for disp in _candidate_displays():
        d = None
        for auth in auths:
            if auth:
                os.environ["XAUTHORITY"] = auth
            else:
                os.environ.pop("XAUTHORITY", None)
            d = x.XOpenDisplay(disp.encode())
            if d:
                break
        if not d:
            continue
        try:
            root = x.XDefaultRootWindow(d)
            out = _size(x, d, root)
            level = _children(x, d, root)
            for depth in range(3):
                nxt = []
                for w in level:
                    if _get(d, w, "STEAM_GAME") == app_id:
                        sz = _size(x, d, w)
                        if sz and sz[0] * sz[1] > 64 * 64 and (
                            not best or sz[0] * sz[1] > best["window"][0] * best["window"][1]
                        ):
                            best = {"window": sz, "output": out, "display": disp}
                    elif depth < 2:
                        nxt.extend(_children(x, d, w))
                level = nxt
        finally:
            x.XCloseDisplay(d)
    return best
