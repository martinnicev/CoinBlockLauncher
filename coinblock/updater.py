"""Update check and self-update.

* check_latest() asks GitHub for the newest release of CoinBlock Launcher and compares
  CalVer versions as dotted numbers (2026.12.02.1 > 2026.12.02; the old 1.x versions
  count as older than any date version).
* stage() downloads the release's SHA256SUMS.txt and the right download
  (CoinBlockLauncher.zip for the portable copy, CoinBlockLauncher-Setup.exe for an
  installed one), checks the SHA-256 and gives up on any mismatch, then unpacks the zip
  into a temp folder. Nothing in the app folder changes at this point.
* After CoinBlock Launcher closes, a second process (a copy of the running exe started
  with --apply-update, see apply_from_plan) waits for it to exit and then:
    - portable: moves the old app files into _previous_version\\ (the rollback copy)
      and copies the new ones in. Only names that are in the download are touched,
      and never manifest\\, emulators\\, native_ports\\ or user_files\\.
    - installed: copies the old exe into _previous_version\\ and runs the new setup
      silently (it installs over the old one; user data lives elsewhere).
  If anything fails, the old files are put back. Then it starts CoinBlock Launcher again.

Only these hosts are ever contacted: api.github.com, github.com,
objects.githubusercontent.com and release-assets.githubusercontent.com (redirects
included).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Optional

from . import __version__, paths

REPO = "martinnicev/CoinBlockLauncher"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
UPDATE_HOSTS = ("api.github.com", "github.com", "objects.githubusercontent.com",
                "release-assets.githubusercontent.com")
EXE_NAME = "CoinBlockLauncher.exe"
ZIP_NAME = "CoinBlockLauncher.zip"
SETUP_NAME = "CoinBlockLauncher-Setup.exe"
SUMS_NAME = "SHA256SUMS.txt"
PREVIOUS_DIR = "_previous_version"
# never replaced, moved or deleted by an update, even if a download contained them
PROTECTED = frozenset(n.lower() for n in (*paths.USER_DATA_DIRS, PREVIOUS_DIR))
UA = f"CoinBlockLauncher/{__version__} (update check)"
MAX_DOWNLOAD = 400 * 1024 * 1024
CHUNK = 256 * 1024
WORK_PREFIX = "CoinBlockUpdate-"


class UpdateError(Exception):
    pass


# ------------------------------------------------------------------ versions
def parse_version(value: Any) -> Optional[tuple[int, ...]]:
    """'v2026.12.02.1' -> (2026, 12, 2, 1). Old semver '1.11.1' -> (0, 1, 11, 1), so it sorts
    below every CalVer. Suffixes after - or + ('2026.12.02-mock') are ignored. None if unreadable."""
    s = str(value or "").strip()
    if s[:1] in ("v", "V"):
        s = s[1:]
    s = re.split(r"[-+\s]", s, maxsplit=1)[0]
    parts = s.split(".")
    if not s or not all(p.isdigit() for p in parts):
        return None
    nums = tuple(int(p) for p in parts)
    return (0, *nums) if nums[0] < 1000 else nums


def compare_versions(a: Any, b: Any) -> int:
    """-1, 0 or 1 like cmp(a, b). Missing trailing parts count as 0 (2026.12.02 == 2026.12.02.0).
    An unreadable version sorts below everything."""
    pa, pb = parse_version(a), parse_version(b)
    if pa is None or pb is None:
        return (pa is not None) - (pb is not None)
    n = max(len(pa), len(pb))
    pa, pb = pa + (0,) * (n - len(pa)), pb + (0,) * (n - len(pb))
    return (pa > pb) - (pa < pb)


def is_newer(remote: Any, local: Any = __version__) -> bool:
    return parse_version(remote) is not None and compare_versions(remote, local) > 0


# ------------------------------------------------------------------ network
def check_host(url: str) -> None:
    u = urllib.parse.urlparse(url)
    host = (u.hostname or "").lower()
    if u.scheme != "https" or host not in UPDATE_HOSTS:
        raise UpdateError(f"Refusing to contact {host or url} for an update.")


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        check_host(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_CheckedRedirects)


def _open(url: str, timeout: float, accept: str = "*/*"):
    check_host(url)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    resp = _opener.open(req, timeout=timeout)
    check_host(resp.geturl())
    return resp


def _rate_limited(exc: urllib.error.HTTPError) -> Optional[int]:
    """Seconds until GitHub's rate limit resets, if this error is one, else None."""
    h = exc.headers or {}
    if exc.code == 429 or (exc.code == 403 and str(h.get("X-RateLimit-Remaining", "")) == "0"):
        try:
            return max(0, int(h.get("X-RateLimit-Reset", "0")) - int(time.time())) or 3600
        except ValueError:
            return 3600
    return None


def check_latest(current: str = __version__, timeout: float = 10,
                 fetch: Optional[Callable[[], dict]] = None) -> dict[str, Any]:
    """Ask GitHub for the newest release. Never raises.

    status: newer | current | offline | rate_limited | error. A failed check is quiet:
    the app keeps working and the next start tries again."""
    try:
        if fetch is not None:
            rel = fetch()
        else:
            with _open(LATEST_URL, timeout, "application/vnd.github+json") as r:
                rel = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        wait = _rate_limited(exc)
        if wait is not None:
            return {"ok": False, "status": "rate_limited", "retry_in": wait, "current": current,
                    "message": f"GitHub asked us to wait (rate limit). Try again in about {max(1, wait // 60)} min."}
        if exc.code == 404:
            return {"ok": True, "status": "current", "current": current, "latest": current,
                    "message": "No releases published yet."}
        return {"ok": False, "status": "error", "current": current, "message": f"GitHub answered {exc.code}."}
    except UpdateError as exc:
        return {"ok": False, "status": "error", "current": current, "message": str(exc)}
    except (urllib.error.URLError, OSError, TimeoutError):
        return {"ok": False, "status": "offline", "current": current,
                "message": "Couldn't reach GitHub. You might be offline."}
    except (ValueError, TypeError):
        return {"ok": False, "status": "error", "current": current, "message": "GitHub sent something unexpected."}
    if not isinstance(rel, dict) or rel.get("draft") or rel.get("prerelease"):
        return {"ok": False, "status": "error", "current": current, "message": "No usable release."}
    tag = str(rel.get("tag_name") or "")
    latest = tag[1:] if tag[:1] in ("v", "V") else tag
    assets: dict[str, str] = {}
    for a in rel.get("assets") or []:
        name, url = a.get("name"), a.get("browser_download_url")
        if isinstance(name, str) and isinstance(url, str):
            try:
                check_host(url)
            except UpdateError:
                continue
            assets[name] = url
    page = str(rel.get("html_url") or RELEASES_PAGE)
    try:
        check_host(page)
    except UpdateError:
        page = RELEASES_PAGE
    return {"ok": True, "status": "newer" if is_newer(latest, current) else "current",
            "current": current, "latest": latest, "tag": tag, "name": rel.get("name") or tag,
            "notes": str(rel.get("body") or ""), "url": page, "published_at": rel.get("published_at"),
            "assets": assets}


def download(url: str, dest: Path, progress: Optional[Callable[[int, int], None]] = None,
             timeout: float = 60) -> Path:
    """Stream url to dest (via dest.part). Allowed hosts only, redirects included."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    done = 0
    try:
        with _open(url, timeout) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            while True:
                chunk = r.read(CHUNK)
                if not chunk:
                    break
                done += len(chunk)
                if done > MAX_DOWNLOAD:
                    raise UpdateError("The download is far bigger than expected; stopped.")
                f.write(chunk)
                if progress:
                    progress(done, total)
        os.replace(part, dest)
    except urllib.error.HTTPError as exc:
        part.unlink(missing_ok=True)
        raise UpdateError(f"Download failed (GitHub answered {exc.code}).") from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        part.unlink(missing_ok=True)
        if isinstance(exc, UpdateError):
            raise
        raise UpdateError("Download failed. Check your connection and try again.") from exc
    except UpdateError:
        part.unlink(missing_ok=True)
        raise
    return dest


# ------------------------------------------------------------------ checksums
def parse_sums(text: str) -> dict[str, str]:
    """SHA256SUMS.txt ('<hex>  name' or '<hex> *name' per line) -> {name: hex}."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(r"^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", line)
        if m:
            out[m.group(2)] = m.group(1).lower()
    return out


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(path: Path, sums: dict[str, str], name: Optional[str] = None) -> str:
    """Check path against its line in SHA256SUMS.txt. On a mismatch (or no line) the file is
    deleted and UpdateError raised, so nothing unverified is ever unpacked or run."""
    name = name or path.name
    expected = sums.get(name)
    if not expected:
        path.unlink(missing_ok=True)
        raise UpdateError(f"{SUMS_NAME} has no checksum for {name}; update cancelled.")
    actual = sha256_file(path)
    if actual != expected:
        path.unlink(missing_ok=True)
        raise UpdateError(f"{name} doesn't match its published SHA-256; update cancelled, nothing was changed.")
    return actual


def safe_extract(zip_path: Path, dest: Path) -> None:
    """Unzip, refusing absolute paths and .. (zip-slip)."""
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            target = (dest / name).resolve()
            if name.startswith("/") or (target != root and root not in target.parents):
                raise UpdateError(f"The download contains an unsafe path ({info.filename}); update cancelled.")
        z.extractall(dest)


def find_app_root(folder: Path) -> Path:
    """The folder in an unpacked zip that holds CoinBlockLauncher.exe (top level or one down)."""
    if (folder / EXE_NAME).is_file():
        return folder
    for sub in sorted(p for p in folder.iterdir() if p.is_dir()):
        if (sub / EXE_NAME).is_file():
            return sub
    raise UpdateError(f"The download has no {EXE_NAME}; update cancelled.")


# ------------------------------------------------------------------ staging (inside the app)
def work_dir(version: str) -> Path:
    safe = re.sub(r"[^0-9A-Za-z.]", "", version) or "new"
    return Path(tempfile.gettempdir()) / f"{WORK_PREFIX}{safe}"


def stage(release: dict[str, Any], mode: str, progress: Optional[Callable[[int, str], None]] = None,
          base: Optional[Path] = None) -> dict[str, Any]:
    """Download + verify (+ unpack) a release. Returns the plan apply_from_plan() runs later."""
    if mode not in ("portable", "installed"):
        raise UpdateError("This copy can't update itself. Download the new version from the release page.")
    assets = release.get("assets") or {}
    want = SETUP_NAME if mode == "installed" else ZIP_NAME
    if want not in assets or SUMS_NAME not in assets:
        raise UpdateError(f"This release has no {want} with checksums; get it from the release page.")
    work = base or work_dir(str(release.get("latest") or "new"))
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    say = progress or (lambda pct, msg: None)
    say(0, "Downloading checksums…")
    sums = parse_sums(download(assets[SUMS_NAME], work / SUMS_NAME).read_text(encoding="utf-8", errors="replace"))

    def prog(done: int, total: int) -> None:
        say(int(done * 90 / total) if total else 0, f"Downloading {want}… {done // (1024 * 1024)} MB")

    target = download(assets[want], work / want, prog)
    say(92, "Checking SHA-256…")
    verify(target, sums, want)
    plan: dict[str, Any] = {"mode": mode, "version": release.get("latest"), "work": str(work)}
    if mode == "portable":
        say(95, "Unpacking…")
        safe_extract(target, work / "new")
        plan["staged"] = str(find_app_root(work / "new"))
    else:
        plan["staged"] = str(target)
    say(100, "Ready to install")
    return plan


def launch_helper(plan: dict[str, Any], app_dir: Path, pid: int, relaunch: bool,
                  popen: Callable[..., Any] = subprocess.Popen) -> list[str]:
    """Start the second process that applies the update once this one (pid) has exited.

    Frozen: a copy of the running exe (so the file being replaced isn't the one running).
    From source: python main.py. Returns the command used."""
    work = Path(plan["work"])
    full = dict(plan, app_dir=str(app_dir), pid=int(pid), relaunch=bool(relaunch),
                result=str(work / "result.json"), log=str(work / "update.log"))
    plan_path = work / "plan.json"
    plan_path.write_text(json.dumps(full, indent=2), encoding="utf-8")
    if paths.is_frozen():
        helper = work / "CoinBlockUpdateHelper.exe"
        shutil.copy2(sys.executable, helper)
        cmd = [str(helper), "--apply-update", str(plan_path)]
    else:
        cmd = [sys.executable, str(Path(__file__).resolve().parent.parent / "main.py"), "--apply-update", str(plan_path)]
    flags = 0
    if os.name == "nt":
        flags = (getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                 | getattr(subprocess, "CREATE_NO_WINDOW", 0))
    popen(cmd, cwd=str(work), close_fds=True, creationflags=flags)
    return cmd


# ------------------------------------------------------------------ applying (the helper process)
def wait_for_exit(pid: int, timeout: float = 120) -> bool:
    """Wait until process pid has ended. True if it did (or never existed)."""
    if not pid or pid == os.getpid():
        return True
    deadline = time.time() + timeout
    if os.name == "nt":
        import ctypes

        k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        h = k32.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
        if not h:
            return True
        try:
            return k32.WaitForSingleObject(h, int(timeout * 1000)) == 0
        finally:
            k32.CloseHandle(h)
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
        except OSError:
            return True
        time.sleep(0.2)
    return False


def _retry(fn: Callable[[], Any], tries: int = 40, delay: float = 0.25) -> Any:
    """Windows keeps an exe locked for a moment after its process exits (and antivirus scans)."""
    for i in range(tries):
        try:
            return fn()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(delay)


def _remove(p: Path) -> None:
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p)
    elif p.exists() or p.is_symlink():
        p.unlink()


def _copy(src: Path, dst: Path) -> None:
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)


def replaceable(staged_root: Path) -> list[str]:
    """Top-level names from the download that may replace app files (never the protected folders)."""
    return sorted(e.name for e in staged_root.iterdir() if e.name.lower() not in PROTECTED)


def apply_portable(staged_root: Path, app_dir: Path, log: Callable[[str], None] = lambda m: None) -> list[str]:
    """Replace the app files in app_dir with the ones in staged_root.

    The old versions of exactly those names are moved into app_dir/_previous_version (the
    rollback copy, replacing an older one). user_files, emulators, native_ports, manifest and
    anything else not in the download are never touched. On any error, everything is put back."""
    staged_root, app_dir = Path(staged_root), Path(app_dir)
    names = replaceable(staged_root)
    if EXE_NAME not in names:
        raise UpdateError(f"The download has no {EXE_NAME}.")
    backup = app_dir / PREVIOUS_DIR
    if backup.exists():
        shutil.rmtree(backup)
    backup.mkdir()
    moved: list[str] = []
    placed: list[str] = []
    try:
        for name in names:
            target = app_dir / name
            if target.exists() or target.is_symlink():
                _retry(lambda t=target, n=name: os.replace(t, backup / n))
                moved.append(name)
                log(f"kept the old {name} in {PREVIOUS_DIR}")
            _copy(staged_root / name, target)
            placed.append(name)
            log(f"installed the new {name}")
    except Exception as exc:
        log(f"failed ({exc}); putting the old files back")
        for name in placed:
            try:
                _remove(app_dir / name)
            except OSError:
                pass
        for name in moved:
            try:
                os.replace(backup / name, app_dir / name)
            except OSError:
                pass
        raise UpdateError(f"Couldn't replace the app files ({exc}). Your previous version was kept.") from exc
    return names


def apply_installer(setup_exe: Path, app_dir: Path, log: Callable[[str], None] = lambda m: None,
                    run: Callable[..., Any] = subprocess.run) -> None:
    """Installed copy: keep the old exe in _previous_version, then run the new setup silently."""
    app_dir = Path(app_dir)
    backup = app_dir / PREVIOUS_DIR
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)
    backup.mkdir(parents=True, exist_ok=True)
    if (app_dir / EXE_NAME).is_file():
        shutil.copy2(app_dir / EXE_NAME, backup / EXE_NAME)
        log(f"kept a copy of the old exe in {PREVIOUS_DIR}")
    setup_log = Path(setup_exe).with_suffix(".log")
    r = run([str(setup_exe), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-",
             "/CLOSEAPPLICATIONS", f"/LOG={setup_log}"], timeout=900)
    code = getattr(r, "returncode", 1)
    log(f"setup finished with code {code}")
    if code != 0:
        raise UpdateError(f"The installer stopped with code {code}; the installed version was left as it was.")


def apply_from_plan(plan_path: Path) -> int:
    """Entry point of the helper process (CoinBlockLauncher.exe --apply-update plan.json)."""
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    log_path = Path(plan.get("log") or Path(plan_path).with_name("update.log"))
    lines: list[str] = []

    def log(msg: str) -> None:
        lines.append(msg)
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
        except OSError:
            pass

    app_dir = Path(plan["app_dir"])
    result: dict[str, Any] = {"version": plan.get("version"), "mode": plan.get("mode"), "ok": False}
    log(f"updating {app_dir} to {plan.get('version')} ({plan.get('mode')})")
    if not wait_for_exit(int(plan.get("pid") or 0)):
        result["error"] = "CoinBlock Launcher didn't close, so the update wasn't applied."
        log(result["error"])
    else:
        try:
            if plan["mode"] == "installed":
                apply_installer(Path(plan["staged"]), app_dir, log)
            else:
                result["replaced"] = apply_portable(Path(plan["staged"]), app_dir, log)
            result["ok"] = True
        except Exception as exc:  # report, never crash silently
            result["error"] = str(exc)
            log(f"error: {exc}")
    result["log"] = lines
    if plan.get("result"):
        try:
            Path(plan["result"]).write_text(json.dumps(result, indent=2), encoding="utf-8")
        except OSError:
            pass
    if plan.get("relaunch"):
        exe = app_dir / EXE_NAME
        try:
            subprocess.Popen([str(exe), "--after-update", str(plan.get("result") or "")], cwd=str(app_dir),
                             close_fds=True)
        except OSError as exc:
            log(f"couldn't start {exe}: {exc}")
    return 0 if result["ok"] else 1


def read_result(path: str) -> Optional[dict[str, Any]]:
    """The helper's result.json, read by the relaunched app (--after-update). Also tidies the work folder."""
    try:
        p = Path(path)
        if not p.name == "result.json" or not p.parent.name.startswith(WORK_PREFIX):
            return None
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def cleanup_old_work(keep: Optional[str] = None) -> None:
    """Delete leftover update folders in %TEMP% (the helper can't delete its own copy)."""
    tmp = Path(tempfile.gettempdir())
    try:
        for p in tmp.glob(f"{WORK_PREFIX}*"):
            if keep and p == Path(keep):
                continue
            if p.is_dir() and time.time() - p.stat().st_mtime > 60:
                shutil.rmtree(p, ignore_errors=True)
    except OSError:
        pass
