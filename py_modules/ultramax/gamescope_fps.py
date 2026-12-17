"""Reads per-app frametimes from gamescope (Gaming Mode compositor).

gamescope exposes `gamescope_control.request_app_performance_stats` (protocol
version 6+), which answers with the time between the two most recent frames of
an app. We poll it a few dozen times per second from a background thread and
turn the samples into average FPS, 1% low and frametime.

Pure ctypes against libwayland-client so the plugin needs no extra packages.
If gamescope is too old or not running, `available` stays False and the UI
shows FPS as unavailable instead of failing.
"""

import ctypes
import ctypes.util
import glob
import os
import select
import threading
import time
from collections import deque


class _Msg(ctypes.Structure):
    _fields_ = [("name", ctypes.c_char_p), ("signature", ctypes.c_char_p), ("types", ctypes.c_void_p)]


class _Iface(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("version", ctypes.c_int),
        ("method_count", ctypes.c_int),
        ("methods", ctypes.POINTER(_Msg)),
        ("event_count", ctypes.c_int),
        ("events", ctypes.POINTER(_Msg)),
    ]


# protocol/gamescope-control.xml (we bind at most version 6)
_REQ = (_Msg * 7)(
    _Msg(b"destroy", b"", None),
    _Msg(b"set_app_target_refresh_cycle", b"2uu", None),
    _Msg(b"take_screenshot", b"3suu", None),
    _Msg(b"display_sleep", b"4uu", None),
    _Msg(b"set_look", b"5hhu", None),
    _Msg(b"unset_look", b"5", None),
    _Msg(b"request_app_performance_stats", b"6u", None),
)
_EVT = (_Msg * 4)(
    _Msg(b"feature_support", b"uuu", None),
    _Msg(b"active_display_info", b"2sssua", None),
    _Msg(b"screenshot_taken", b"3s", None),
    _Msg(b"app_performance_stats", b"6uuu", None),
)
_IFACE = _Iface(b"gamescope_control", 6, 7, _REQ, 4, _EVT)

_GLOBAL_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32)
_REMOVE_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32)
_U3_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32)
_DISP_CB = ctypes.CFUNCTYPE(
    None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32, ctypes.c_void_p
)
_STR_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)

REQ_PERF_STATS = 6


class _Conn:
    def __init__(self):
        name = ctypes.util.find_library("wayland-client") or "libwayland-client.so.0"
        self.wl = wl = ctypes.CDLL(name)
        wl.wl_display_connect.argtypes = [ctypes.c_char_p]
        wl.wl_display_connect.restype = ctypes.c_void_p
        wl.wl_display_disconnect.argtypes = [ctypes.c_void_p]
        wl.wl_display_roundtrip.argtypes = [ctypes.c_void_p]
        wl.wl_display_dispatch.argtypes = [ctypes.c_void_p]
        wl.wl_display_dispatch_pending.argtypes = [ctypes.c_void_p]
        wl.wl_display_flush.argtypes = [ctypes.c_void_p]
        wl.wl_display_get_fd.argtypes = [ctypes.c_void_p]
        wl.wl_proxy_get_version.argtypes = [ctypes.c_void_p]
        wl.wl_proxy_get_version.restype = ctypes.c_uint32
        wl.wl_proxy_add_listener.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
        wl.wl_proxy_marshal_flags.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_Iface), ctypes.c_uint32, ctypes.c_uint32
        ]
        wl.wl_proxy_marshal_flags.restype = ctypes.c_void_p

        self.display = None
        self.control = None
        self.version = 0
        self.on_frame = None

        # keep callbacks alive for the life of the connection
        self._cbs = [
            _GLOBAL_CB(self._global),
            _REMOVE_CB(lambda *a: None),
            _U3_CB(lambda *a: None),
            _DISP_CB(lambda *a: None),
            _STR_CB(lambda *a: None),
            _U3_CB(self._perf),
        ]
        addr = lambda f: ctypes.cast(f, ctypes.c_void_p).value  # noqa: E731
        self._reg_listener = (ctypes.c_void_p * 2)(addr(self._cbs[0]), addr(self._cbs[1]))
        self._ctl_listener = (ctypes.c_void_p * 4)(*(addr(c) for c in self._cbs[2:]))

    def connect(self):
        # Decky runs us as root; gamescope's socket lives in deck's runtime dir.
        rt = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/1000"
        if not os.path.isdir(rt):
            rt = "/run/user/1000"
        os.environ["XDG_RUNTIME_DIR"] = rt
        names = [os.path.basename(p) for p in sorted(glob.glob(os.path.join(rt, "gamescope-*"))) if not p.endswith(".lock")]
        for n in names + [None]:
            d = self.wl.wl_display_connect(n.encode() if n else None)
            if not d:
                continue
            self.display = d
            reg_iface = _Iface.in_dll(self.wl, "wl_registry_interface")
            reg = self.wl.wl_proxy_marshal_flags(
                d, 1, ctypes.byref(reg_iface), self.wl.wl_proxy_get_version(d), 0, None
            )
            self.wl.wl_proxy_add_listener(reg, self._reg_listener, None)
            self.wl.wl_display_roundtrip(d)
            if self.control and self.version >= 6:
                self.wl.wl_display_roundtrip(d)
                return True
            self.close()
        return False

    def _global(self, _data, registry, name, iface, version):
        if self.control or not iface or iface != b"gamescope_control":
            return
        self.version = min(int(version), 6)
        self.control = self.wl.wl_proxy_marshal_flags(
            registry, 0, ctypes.byref(_IFACE), self.version, 0,
            ctypes.c_uint32(name), ctypes.c_char_p(_IFACE.name), ctypes.c_uint32(self.version), None,
        )
        if self.control:
            self.wl.wl_proxy_add_listener(self.control, self._ctl_listener, None)

    def _perf(self, _data, _ctl, app_id, lo, hi):
        if self.on_frame:
            self.on_frame(int(app_id), (int(hi) << 32) | int(lo))

    def request(self, app_id):
        self.wl.wl_proxy_marshal_flags(self.control, REQ_PERF_STATS, None, self.version, 0, ctypes.c_uint32(app_id))
        self.wl.wl_display_flush(self.display)

    def pump(self, timeout):
        fd = self.wl.wl_display_get_fd(self.display)
        r, _, _ = select.select([fd], [], [], timeout)
        if r and self.wl.wl_display_dispatch(self.display) < 0:
            raise OSError("gamescope connection lost")

    def close(self):
        if self.display:
            self.wl.wl_display_disconnect(self.display)
        self.display = None
        self.control = None
        self.version = 0


class FpsMonitor:
    """Background sampler. Call touch(app_id) whenever the UI wants numbers;
    it stops polling by itself a few seconds after the UI goes away."""

    POLL_S = 0.03
    IDLE_STOP_S = 6.0

    def __init__(self, logger=None):
        self.log = logger
        self.lock = threading.Lock()
        self.samples = deque()  # (t, frametime_ns)
        self.app_id = 0
        self.last_touch = 0.0
        self.available = None  # None = unknown yet
        self.error = ""
        self._thread = None

    def touch(self, app_id):
        with self.lock:
            if int(app_id or 0) != self.app_id:
                self.samples.clear()
            self.app_id = int(app_id or 0)
            self.last_touch = time.monotonic()
        if not (self._thread and self._thread.is_alive()):
            self._thread = threading.Thread(target=self._run, name="ultramax-fps", daemon=True)
            self._thread.start()

    def _on_frame(self, app_id, ft_ns):
        if app_id != self.app_id or not (0 < ft_ns < 2_000_000_000):
            return
        now = time.monotonic()
        with self.lock:
            # gamescope returns the latest delta; skip exact repeats of the
            # same frame so slow games are not over-weighted.
            if self.samples and self.samples[-1][1] == ft_ns and now - self.samples[-1][0] < ft_ns / 1e9:
                return
            self.samples.append((now, ft_ns))
            while self.samples and now - self.samples[0][0] > 10:
                self.samples.popleft()

    def _run(self):
        conn = None
        try:
            conn = _Conn()
            if not conn.connect():
                self.available = False
                self.error = "gamescope stats not available (Gaming Mode with a recent SteamOS needed)"
                return
            self.available = True
            conn.on_frame = self._on_frame
            while time.monotonic() - self.last_touch < self.IDLE_STOP_S:
                if self.app_id:
                    conn.request(self.app_id)
                conn.pump(self.POLL_S)
                time.sleep(self.POLL_S)
        except Exception as e:  # noqa: BLE001
            self.available = False
            self.error = f"FPS reader error: {e}"
            from . import crashlog
            crashlog.crash("FPS reader (gamescope)")
            if self.log:
                self.log.warning(self.error)
        finally:
            if conn:
                conn.close()

    def stats(self):
        now = time.monotonic()
        with self.lock:
            recent = [ft for t, ft in self.samples if now - t <= 1.0]
            window = [ft for _, ft in self.samples]
        out = {"fps": None, "fps_low1": None, "frametime_ms": None, "fps_available": self.available, "fps_error": self.error}
        if recent:
            mean = sum(recent) / len(recent)
            out["fps"] = round(1e9 / mean, 1)
            out["frametime_ms"] = round(mean / 1e6, 2)
        if len(window) >= 20:
            worst = sorted(window, reverse=True)
            n = max(1, len(worst) // 100)
            out["fps_low1"] = round(1e9 / (sum(worst[:n]) / n), 1)
        return out
