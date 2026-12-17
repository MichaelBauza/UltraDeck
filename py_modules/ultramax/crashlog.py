"""Error and crash logging for UltraMax.

Everything lands in one folder (by default ~/homebrew/logs/UltraMax/crash):

  errors.log            every warning/error, safety event and failed tweak,
                        one timestamped line each (rotated at 512 KB, 3 kept)
  crash-<time>.txt      full report for each unexpected exception: traceback,
                        the plugin state and a hardware snapshot
  guardian.log          what the independent guardian process did

The UI can list and show these files in Gaming Mode; in Desktop Mode open the
folder in Dolphin.
"""

import asyncio
import datetime
import glob
import json
import logging
import logging.handlers
import os
import sys
import threading
import traceback

MAX_CRASH_FILES = 20
MAX_VIEW_BYTES = 200_000

_dir = None
_file_logger = None
_context = None  # callable returning a dict snapshot for crash reports


def _chmod(path, mode):
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def init(log_dir, context=None, attach_to=None):
    """Create the folder, start errors.log, install global exception hooks.
    attach_to: an existing logger whose WARNING+ records should also go to errors.log."""
    global _dir, _file_logger, _context
    _dir = log_dir
    _context = context
    os.makedirs(_dir, exist_ok=True)
    _chmod(_dir, 0o755)  # readable by the deck user (plugin runs as root)

    path = os.path.join(_dir, "errors.log")
    h = logging.handlers.RotatingFileHandler(path, maxBytes=512_000, backupCount=3, encoding="utf-8")
    h.setLevel(logging.WARNING)
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S"))
    _file_logger = logging.getLogger("ultramax.crashlog")
    _file_logger.setLevel(logging.INFO)
    _file_logger.propagate = False
    for old in list(_file_logger.handlers):
        _file_logger.removeHandler(old)
    _file_logger.addHandler(h)
    if attach_to is not None and not any(getattr(x, "_ultramax", False) for x in attach_to.handlers):
        h2 = logging.handlers.RotatingFileHandler(path, maxBytes=512_000, backupCount=3, encoding="utf-8")
        h2.setLevel(logging.WARNING)
        h2.setFormatter(h.formatter)
        h2._ultramax = True
        attach_to.addHandler(h2)
    if not os.path.exists(path):
        open(path, "a").close()
    _chmod(path, 0o644)

    def _sys_hook(t, v, tb):
        crash("unhandled exception", (t, v, tb))
        sys.__excepthook__(t, v, tb)

    def _thread_hook(args):
        crash(f"unhandled exception in thread {args.thread.name if args.thread else '?'}",
              (args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = _sys_hook
    threading.excepthook = _thread_hook


def install_asyncio_handler(loop):
    def _handler(lp, ctx):
        exc = ctx.get("exception")
        if exc is not None:
            crash(f"asyncio: {ctx.get('message', 'task error')}", (type(exc), exc, exc.__traceback__))
        else:
            event("error", f"asyncio: {ctx.get('message')}")
        lp.default_exception_handler(ctx)

    loop.set_exception_handler(_handler)


def event(level, msg):
    """A one-line entry in errors.log. level: info|warning|error."""
    if _file_logger:
        _file_logger.log({"info": logging.WARNING, "warning": logging.WARNING, "error": logging.ERROR}.get(level, logging.WARNING),
                         msg if level != "info" else f"[event] {msg}")


def crash(where, exc_info=None, extra=None):
    """Write a full crash report and a pointer line in errors.log. Returns the file name."""
    if not _dir:
        return None
    if exc_info is None:
        exc_info = sys.exc_info()
    now = datetime.datetime.now()
    name = f"crash-{now:%Y%m%d-%H%M%S}-{now.microsecond // 1000:03d}.txt"
    lines = [
        f"UltraMax crash report  {now:%Y-%m-%d %H:%M:%S}",
        f"Where: {where}",
        "",
        "Traceback:",
        "".join(traceback.format_exception(*exc_info)) if exc_info and exc_info[0] else "(no traceback)",
    ]
    snap = {}
    try:
        snap = _context() if _context else {}
    except Exception as e:  # noqa: BLE001 - never fail while reporting a failure
        snap = {"snapshot_error": repr(e)}
    if extra:
        snap["extra"] = extra
    lines += ["", "Snapshot:", json.dumps(snap, indent=1, default=str)]
    path = os.path.join(_dir, name)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        _chmod(path, 0o644)
    except OSError:
        return None
    err = exc_info[1] if exc_info else None
    event("error", f"CRASH in {where}: {err!r} -> {name}")
    _prune()
    return name


def _prune():
    files = sorted(glob.glob(os.path.join(_dir, "crash-*.txt")))
    for old in files[:-MAX_CRASH_FILES]:
        try:
            os.remove(old)
        except OSError:
            pass


def guarded(where):
    """Decorator for async API methods: log a crash report, then re-raise."""

    def deco(fn):
        async def wrapper(*a, **kw):
            try:
                return await fn(*a, **kw)
            except asyncio.CancelledError:
                raise
            except Exception:
                crash(where)
                raise

        wrapper.__name__ = fn.__name__
        wrapper.__doc__ = fn.__doc__
        return wrapper

    return deco


# ------------------------------------------------------------ viewer API


def folder():
    return _dir


def list_files():
    if not _dir or not os.path.isdir(_dir):
        return []
    out = []
    for p in os.listdir(_dir):
        full = os.path.join(_dir, p)
        if os.path.isfile(full):
            st = os.stat(full)
            out.append({"name": p, "size": st.st_size, "mtime": st.st_mtime})
    # newest first, errors.log pinned on top
    out.sort(key=lambda x: (x["name"] != "errors.log", -x["mtime"]))
    return out


def read_file(name):
    safe = os.path.basename(str(name))
    path = os.path.join(_dir or "", safe)
    if not _dir or safe != name or not os.path.isfile(path):
        return {"name": safe, "text": "(file not found)", "truncated": False}
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if size > MAX_VIEW_BYTES:
            f.seek(size - MAX_VIEW_BYTES)
        data = f.read().decode("utf-8", "replace")
    return {"name": safe, "text": data, "truncated": size > MAX_VIEW_BYTES}


def clear():
    for f in list_files():
        p = os.path.join(_dir, f["name"])
        try:
            if f["name"] == "errors.log":
                open(p, "w").close()
            else:
                os.remove(p)
        except OSError:
            pass
