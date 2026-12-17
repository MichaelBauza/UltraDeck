"""In-app updater: pulls the latest UltraMax from GitHub, verifies it, swaps it
in place (settings and logs live elsewhere and are kept), keeps a backup of
the previous version for one-tap roll back, then restarts Decky.

Works for a public repo with no setup. For a private repo, put a GitHub token
with read access to the repo in  ~/homebrew/settings/UltraMax/github_token
"""

import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import time

REPO = "MichaelBauza/UltraDeck"
BRANCH = "main"
API = f"https://api.github.com/repos/{REPO}"
CLEAN_ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/root"}
# What an update replaces inside the plugin folder (everything else is left alone).
PAYLOAD = ["plugin.json", "package.json", "main.py", "py_modules", "dist", "LICENSE", "README.md"]
SCRIPTS = {"scripts/uninstall.sh": "uninstall.sh", "scripts/ultramax": "ultramax"}
CHECK_TTL_S = 600


class UpdateError(RuntimeError):
    pass


def _vtuple(v):
    out = []
    for part in str(v or "0").split("."):
        num = "".join(ch for ch in part if ch.isdigit())
        out.append(int(num) if num else 0)
    return tuple(out + [0] * (3 - len(out)))


def newer(latest, current):
    return _vtuple(latest) > _vtuple(current)


class Updater:
    def __init__(self, plugin_dir, settings_dir, data_dir, current_version, log=None):
        self.plugin_dir = plugin_dir
        self.token_path = os.path.join(settings_dir, "github_token")
        self.backup_dir = os.path.join(data_dir, "backup")
        self.current = current_version or "0.0.0"
        self.log = log
        self.cache = None  # (time, result)
        self.busy = False

    # ------------------------------------------------------------ http

    def _curl(self, url, out_path=None, accept="application/vnd.github+json", timeout=60):
        cmd = ["/usr/bin/curl", "-fsSL", "--max-time", str(timeout), "-H", f"Accept: {accept}",
               "-H", "User-Agent: UltraMax-updater"]
        token = self._token()
        if token:
            cmd += ["-H", f"Authorization: Bearer {token}"]
        if out_path:
            cmd += ["-o", out_path]
        cmd.append(url)
        r = subprocess.run(cmd, env=CLEAN_ENV, capture_output=True, timeout=timeout + 10)
        if r.returncode != 0:
            err = r.stderr.decode(errors="replace").strip()
            if "404" in err:
                raise UpdateError(
                    "GitHub returned 404. The repo is private: make it public, or add a read-only token "
                    f"in {self.token_path}."
                )
            if "403" in err:
                raise UpdateError("GitHub refused the request (rate limit or token). Try again in a few minutes.")
            raise UpdateError(f"Couldn't reach GitHub ({err or 'no network'}).")
        return r.stdout

    def _token(self):
        try:
            with open(self.token_path) as f:
                return f.read().strip() or None
        except OSError:
            return None

    # ------------------------------------------------------------ check

    def check(self, force=False):
        if not force and self.cache and time.time() - self.cache[0] < CHECK_TTL_S:
            return self.cache[1]
        res = {"current": self.current, "latest": None, "available": False, "commit": None, "error": "",
               "backup": self.backup_version(), "checked": time.time()}
        try:
            raw = self._curl(f"{API}/contents/package.json?ref={BRANCH}", accept="application/vnd.github.raw+json", timeout=20)
            res["latest"] = json.loads(raw)["version"]
            res["available"] = newer(res["latest"], self.current)
            try:
                c = json.loads(self._curl(f"{API}/commits/{BRANCH}", timeout=20))
                res["commit"] = c["sha"][:7]
                res["commit_msg"] = c["commit"]["message"].splitlines()[0][:120]
            except Exception:  # noqa: BLE001 - commit info is optional
                pass
        except UpdateError as e:
            res["error"] = str(e)
        except Exception as e:  # noqa: BLE001
            res["error"] = f"Update check failed: {e}"
        self.cache = (time.time(), res)
        return res

    # ------------------------------------------------------------ install

    def _verify(self, src):
        """Refuse anything that isn't a complete, loadable UltraMax build."""
        try:
            with open(os.path.join(src, "plugin.json")) as f:
                pj = json.load(f)
            with open(os.path.join(src, "package.json")) as f:
                pk = json.load(f)
        except (OSError, ValueError) as e:
            raise UpdateError(f"download is missing plugin.json/package.json ({e})")
        if pj.get("name") != "UltraMax":
            raise UpdateError("download is not UltraMax")
        idx = os.path.join(src, "dist", "index.js")
        if not os.path.isfile(idx) or os.path.getsize(idx) < 1000:
            raise UpdateError("download has no built frontend (dist/index.js)")
        for root, _, files in os.walk(src):
            for fn in files:
                if fn.endswith(".py") and "/tools" not in root and "/tests" not in root:
                    path = os.path.join(root, fn)
                    try:
                        with open(path, encoding="utf-8") as f:
                            compile(f.read(), path, "exec")  # syntax check only, writes nothing
                    except (SyntaxError, UnicodeDecodeError) as e:
                        raise UpdateError(f"download has a Python error in {fn}: {e}")
        return pk.get("version", "?")

    def _copy_payload(self, src, dest):
        for name in PAYLOAD:
            s, d = os.path.join(src, name), os.path.join(dest, name)
            if not os.path.exists(s):
                continue
            if os.path.isdir(d):
                shutil.rmtree(d)
            elif os.path.exists(d):
                os.remove(d)
            if os.path.isdir(s):
                shutil.copytree(s, d, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy2(s, d)
        for s_rel, d_name in SCRIPTS.items():
            s = os.path.join(src, s_rel)
            if os.path.exists(s):
                shutil.copy2(s, os.path.join(dest, d_name))
                os.chmod(os.path.join(dest, d_name), 0o755)

    def backup_version(self):
        try:
            with open(os.path.join(self.backup_dir, "package.json")) as f:
                return json.load(f).get("version")
        except (OSError, ValueError):
            return None

    def install_latest(self):
        if self.busy:
            raise UpdateError("an update is already running")
        self.busy = True
        tmp = tempfile.mkdtemp(prefix="ultramax-update-")
        try:
            tgz = os.path.join(tmp, "src.tar.gz")
            self._curl(f"{API}/tarball/{BRANCH}", out_path=tgz, accept="application/vnd.github+json", timeout=120)
            ex = os.path.join(tmp, "x")
            os.makedirs(ex)
            with tarfile.open(tgz) as t:
                try:
                    t.extractall(ex, filter="data")  # blocks path traversal / links outside
                except TypeError:  # very old Python without extraction filters
                    for m in t.getmembers():
                        if m.name.startswith("/") or ".." in m.name.split("/") or m.issym() or m.islnk():
                            raise UpdateError(f"unsafe path in download: {m.name}")
                    t.extractall(ex)
            tops = [d for d in os.listdir(ex) if os.path.isdir(os.path.join(ex, d))]
            if len(tops) != 1:
                raise UpdateError("unexpected download layout")
            src = os.path.join(ex, tops[0])
            version = self._verify(src)

            # back up what's installed now, then swap in place
            if os.path.isdir(self.backup_dir):
                shutil.rmtree(self.backup_dir)
            os.makedirs(self.backup_dir)
            self._copy_payload(self.plugin_dir, self.backup_dir)
            try:
                self._copy_payload(src, self.plugin_dir)
            except Exception:
                self._copy_payload(self.backup_dir, self.plugin_dir)  # put the old one back
                raise
            if self.log:
                self.log.warning(f"updated UltraMax {self.current} -> {version}")
            return version
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            self.busy = False

    def rollback(self):
        v = self.backup_version()
        if not v:
            raise UpdateError("no previous version saved")
        self._copy_payload(self.backup_dir, self.plugin_dir)
        if self.log:
            self.log.warning(f"rolled back UltraMax {self.current} -> {v}")
        return v


def schedule_decky_restart(delay_s=3):
    """Restart Decky a few seconds from now, from outside our own process, so
    the UI gets its reply first. Same mechanism Decky's own updater relies on."""
    unit = f"ultramax-restart-{int(time.time())}"
    r = subprocess.run(
        ["/usr/bin/systemd-run", f"--unit={unit}", "--collect", "--quiet", f"--on-active={delay_s}",
         "/usr/bin/systemctl", "restart", "plugin_loader"],
        env=CLEAN_ENV, capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise UpdateError(f"couldn't schedule Decky restart: {r.stderr.strip()}")
