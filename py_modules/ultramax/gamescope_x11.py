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


def _open():
    """Open the gamescope Xwayland that carries the control atoms."""
    x = _x()
    if "XAUTHORITY" not in os.environ and os.path.exists("/home/deck/.Xauthority"):
        os.environ["XAUTHORITY"] = "/home/deck/.Xauthority"
    for disp in _candidate_displays():
        d = x.XOpenDisplay(disp.encode())
        if not d:
            continue
        root = x.XDefaultRootWindow(d)
        if _get(d, root, "GAMESCOPE_FOCUSED_APP") is not None or _get(d, root, "GAMESCOPE_NEW_SCALING_FILTER") is not None:
            return d, root
        x.XCloseDisplay(d)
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
