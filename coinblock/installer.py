"""One-click installs of emulators, libretro cores and native ports.

Downloads only the official Windows builds listed in catalog.py, from the hosts
in catalog.ALLOWED_HOSTS. Native ports are pinned to one reviewed release and
checked against its SHA-256 before anything is unpacked or run. Files go into
CoinBlock Launcher's own emulators/ and native_ports/ folders; it unpacks them and points
CoinBlock Launcher at the exe. It never downloads games, BIOS, firmware or keys.

Runs on a background thread and reports through events:
    {"type": "install_progress", "key", "percent", "message"}
    {"type": "install_done", "key", "ok", "message", "path", "needs_pick"}
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Optional

from . import catalog, paths, runners

UA = "CoinBlockLauncher-installer (+https://github.com)"
CHUNK = 256 * 1024
MAX_PARALLEL_DOWNLOADS = 3


class InstallError(Exception):
    pass


def _check_host(url: str) -> None:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if urllib.parse.urlparse(url).scheme != "https" or not any(
            host == h or host.endswith("." + h) for h in catalog.ALLOWED_HOSTS):
        raise InstallError(f"Refusing to download from {host or url}.")


def _open(url: str, timeout: float = 30):
    _check_host(url)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    resp = urllib.request.urlopen(req, timeout=timeout)
    _check_host(resp.geturl())  # after redirects
    return resp


def resolve_download(install: dict[str, Any]) -> tuple[str, Optional[str]]:
    """(url, expected sha256 or None) for an install entry.

    A pinned port (tag + asset_name + sha256 in catalog.PORT_PINS) always downloads
    exactly that reviewed file. Anything else uses the newest matching release and,
    when GitHub publishes a digest for that asset, checks against it."""
    if install.get("sha256") and install.get("tag") and install.get("asset_name"):
        url = (f"https://github.com/{install['repo']}/releases/download/"
               f"{urllib.parse.quote(install['tag'])}/{urllib.parse.quote(install['asset_name'])}")
        return url, install["sha256"].lower()
    if install["kind"] == "url":
        return install["url"], (install.get("sha256") or None)
    rx = re.compile(install["asset"], re.I)
    try:
        with _open(f"https://api.github.com/repos/{install['repo']}/releases?per_page=5", 20) as r:
            releases = json.loads(r.read().decode("utf-8"))
        for rel in releases:
            if rel.get("draft"):
                continue
            for a in rel.get("assets", []):
                if rx.search(a.get("name", "")):
                    digest = a.get("digest") or ""
                    sha = digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else None
                    return a["browser_download_url"], sha
    except Exception:
        pass
    return resolve_url(install, skip_api=True), None


def resolve_url(install: dict[str, Any], skip_api: bool = False) -> str:
    """Newest matching asset of a GitHub release, else the pinned URL."""
    if install["kind"] == "url":
        return install["url"]
    rx = re.compile(install["asset"], re.I)
    if skip_api:
        return _resolve_from_page(install, rx)
    try:
        with _open(f"https://api.github.com/repos/{install['repo']}/releases?per_page=5", 20) as r:
            releases = json.loads(r.read().decode("utf-8"))
        for rel in releases:
            if rel.get("draft"):
                continue
            for a in rel.get("assets", []):
                if rx.search(a.get("name", "")):
                    return a["browser_download_url"]
    except Exception:
        pass
    return _resolve_from_page(install, rx)


def _resolve_from_page(install: dict[str, Any], rx: "re.Pattern[str]") -> str:
    # API refused (rate limit / offline API): read the public release page instead
    try:
        with _open(f"https://github.com/{install['repo']}/releases/latest", 20) as r:
            final = r.geturl()
        m = re.search(r"/releases/tag/([^/?#]+)", final)
        if m:
            with _open(f"https://github.com/{install['repo']}/releases/expanded_assets/{m.group(1)}", 20) as r:
                html = r.read().decode("utf-8", "replace")
            for href in re.findall(r'href="(/[^"]+/releases/download/[^"]+)"', html):
                if rx.search(urllib.parse.unquote(href.rsplit("/", 1)[-1])):
                    return "https://github.com" + href
    except Exception:
        pass
    if install.get("pinned_url"):
        return install["pinned_url"]
    raise InstallError("Couldn't find a Windows download in the latest releases. Use the download page instead.")


# ------------------------------------------------------------------ repo trust
_TRUST_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def repo_info(repo: str) -> dict[str, Any]:
    """Public facts about a port's GitHub repo, shown before an unreviewed install:
    how old it is, its stars, when it last changed, and whether it's archived."""
    hit = _TRUST_CACHE.get(repo)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    with _open(f"https://api.github.com/repos/{repo}", 20) as r:
        d = json.loads(r.read().decode("utf-8"))
    from datetime import datetime, timezone
    created = d.get("created_at") or ""
    age_days = None
    if created:
        age_days = (datetime.now(timezone.utc) - datetime.fromisoformat(created.replace("Z", "+00:00"))).days
    info = {"repo": repo, "created_at": created, "age_days": age_days,
            "stars": int(d.get("stargazers_count") or 0), "pushed_at": d.get("pushed_at") or "",
            "archived": bool(d.get("archived")), "owner": (d.get("owner") or {}).get("login", "")}
    _TRUST_CACHE[repo] = (time.time(), info)
    return info


def trust_warning(info: dict[str, Any]) -> str:
    """One plain sentence on what looks risky about a repo, or '' when nothing does."""
    flags = []
    if info.get("age_days") is not None and info["age_days"] < 30:
        flags.append(f"the project is only {info['age_days']} days old")
    if info.get("stars", 0) < 10:
        flags.append(f"it has {info.get('stars', 0)} stars")
    if info.get("archived"):
        flags.append("it's archived")
    return ("Be careful: " + " and ".join(flags) + ".") if flags else ""


# ------------------------------------------------------------------ unpacking
def _safe_target(root: Path, name: str) -> Path:
    t = (root / name).resolve()
    if root.resolve() not in t.parents and t != root.resolve():
        raise InstallError(f"Archive has an unsafe path: {name}")
    return t


def unpack(archive: Path, dest: Path, kind: str) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    if kind == "zip":
        with zipfile.ZipFile(archive) as z:
            for m in z.infolist():
                _safe_target(dest, m.filename)
            z.extractall(dest)
    elif kind == "tar.gz":
        with tarfile.open(archive, "r:gz") as t:
            for m in t.getmembers():
                _safe_target(dest, m.name)
            t.extractall(dest)
    elif kind in ("7z", "rar"):
        # 1) 7-Zip if the player has it; 2) Windows' own tar.exe (libarchive), which
        #    reads 7z/rar on current Windows 11 builds.
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        tries: list[list[str]] = []
        for pf in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
            if pf and (Path(pf) / "7-Zip" / "7z.exe").is_file():
                tries.append([str(Path(pf) / "7-Zip" / "7z.exe"), "x", "-y", f"-o{dest}", str(archive)])
        tar = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
        if tar.is_file():
            tries.append([str(tar), "-xf", str(archive), "-C", str(dest)])
        elif shutil.which("bsdtar"):
            tries.append([shutil.which("bsdtar"), "-xf", str(archive), "-C", str(dest)])
        err = "no unpacker found"
        for cmd in tries:
            r = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags)
            if r.returncode == 0:
                return
            err = (r.stderr or r.stdout or "").strip()[:200]
        raise InstallError(f"Couldn't unpack the .{kind} file ({err}). Install 7-Zip and press Install again, "
                           "or use the download page.")
    else:
        raise InstallError(f"Unknown archive type {kind}")


def find_exes(root: Path, wanted: Optional[str] = None) -> list[Path]:
    exes = [p for p in runners._walk_files(root, max_depth=5)
            if p.suffix.lower() == ".exe" and not runners.is_helper_exe(p.name)]
    if wanted:
        hit = [p for p in exes if p.name.lower() == wanted.lower()]
        return sorted(hit, key=lambda p: len(p.parts))
    return sorted(exes, key=lambda p: len(p.parts))


def open_program(exe: Path) -> None:
    """Start a program on its own (setup programs, builders)."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen([str(exe)], cwd=str(exe.parent), creationflags=flags)


def _first_match(folder: Path, pattern: str, exts: tuple[str, ...]) -> Optional[Path]:
    hits = [p for p in runners._walk_files(folder, max_depth=5)
            if p.suffix.lower() in exts and re.search(pattern, p.name, re.I)]
    return sorted(hits, key=lambda p: len(p.parts))[0] if hits else None


def configure_port(state: Any, game_id: str, index: int, port: dict[str, Any], folder: Path) -> None:
    """Store what CoinBlock Launcher needs to start this port: launch args, its builder, which port it is."""
    changes: dict[str, Any] = {"port_index": index, "launch_args_template": list(port.get("launch_args") or [])}
    if port.get("build_tool"):
        tool = _first_match(folder, port["build_tool"], (".exe", ".cmd", ".bat"))
        if tool is not None:
            changes["build_tool_path"] = runners.storable(tool)
            changes["build_args_template"] = list(port.get("build_args") or [])
    state.update_native(game_id, **changes)


def switch_to_built(state: Any, game_id: str) -> Optional[Path]:
    """After a builder ran: point the game at the program it made (exe_after), once it exists."""
    n = state.native_override(game_id)
    idx = n.get("port_index")
    lst = catalog.ports(game_id)
    if idx is None or not (0 <= idx < len(lst)) or not lst[idx].get("exe_after"):
        return None
    pat = lst[idx]["exe_after"]
    cur = n.get("executable_path") or ""
    if cur and re.search(pat, Path(cur).name, re.I) and paths.resolve_user_path(cur).is_file():
        return None
    folder = paths.base_dir() / "native_ports" / game_id
    hit = _first_match(folder, pat, (".exe",)) if folder.is_dir() else None
    if hit is None:
        return None
    state.update_native(game_id, executable_path=runners.storable(hit), build_tool_path=None, build_args_template=None)
    return hit


# ------------------------------------------------------------------ VC++ runtime
VCREDIST_URL = "https://aka.ms/vs/17/release/vc_redist.x64.exe"


def vcredist_missing() -> bool:
    """True on Windows when the 64-bit Visual C++ 2015-2022 runtime isn't installed."""
    if os.name != "nt":
        return False
    sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    return not all((sys32 / n).is_file() for n in ("vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"))


def run_elevated(exe: Path, params: str) -> int:
    """Start an installer that needs admin rights (shows the Windows UAC prompt) and wait.

    subprocess can't start a requireAdministrator exe from a normal process
    (error 740), so this goes through ShellExecuteExW with the 'runas' verb."""
    if os.name != "nt":
        return subprocess.run([str(exe), *params.split()]).returncode
    import ctypes
    from ctypes import wintypes

    class SEI(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    sei = SEI(cbSize=ctypes.sizeof(SEI), fMask=0x40, lpVerb="runas", lpFile=str(exe),
              lpParameters=params, nShow=1)  # 0x40 = SEE_MASK_NOCLOSEPROCESS
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)) or not sei.hProcess:
        return 1223  # the player said No to the permission prompt
    ctypes.windll.kernel32.WaitForSingleObject(sei.hProcess, 0xFFFFFFFF)
    code = wintypes.DWORD()
    ctypes.windll.kernel32.GetExitCodeProcess(sei.hProcess, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(sei.hProcess)
    return int(code.value)


# ------------------------------------------------------------------ manager
class InstallManager:
    def __init__(self, state: Any, emit: Callable[[dict[str, Any]], None]):
        self._state = state
        self._emit = emit
        self._jobs: dict[str, threading.Thread] = {}
        self._lock = threading.Lock()
        self._vc_lock = threading.Lock()
        # A few downloads at a time instead of all at once: with everything in parallel every
        # game finished at the very end; this way the first ones are playable within minutes.
        self._dl_slots = threading.BoundedSemaphore(MAX_PARALLEL_DOWNLOADS)

    def busy(self) -> list[str]:
        with self._lock:
            return [k for k, t in self._jobs.items() if t.is_alive()]

    def _start(self, key: str, fn: Callable[[], dict[str, Any]]) -> None:
        with self._lock:
            t = self._jobs.get(key)
            if t and t.is_alive():
                raise InstallError("Already installing.")

            def run() -> None:
                try:
                    res = fn()
                    self._emit({"type": "install_done", "key": key, "ok": True, **res})
                except Exception as exc:  # noqa: BLE001 - shown to the player
                    msg = str(exc) if isinstance(exc, InstallError) else f"Install failed: {exc}"
                    self._emit({"type": "install_done", "key": key, "ok": False, "message": msg})

            t = threading.Thread(target=run, name=f"install-{key}", daemon=True)
            self._jobs[key] = t
            t.start()

    def _progress(self, key: str, percent: Optional[float], message: str) -> None:
        self._emit({"type": "install_progress", "key": key,
                    "percent": None if percent is None else round(percent, 1), "message": message})

    def _download(self, key: str, url: str, dest: Path, label: str,
                  expected_sha256: Optional[str] = None) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        if not self._dl_slots.acquire(blocking=False):
            self._progress(key, 0, f"Waiting to download {label}…")
            self._dl_slots.acquire()
        try:
            return self._download_now(key, url, dest, tmp, label, expected_sha256)
        finally:
            self._dl_slots.release()

    def _download_now(self, key: str, url: str, dest: Path, tmp: Path, label: str,
                      expected_sha256: Optional[str]) -> Path:
        self._progress(key, 0, f"Downloading {label}…")
        h = hashlib.sha256()
        with _open(url, 60) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            got, last = 0, -5.0
            while True:
                buf = r.read(CHUNK)
                if not buf:
                    break
                f.write(buf)
                h.update(buf)
                got += len(buf)
                if total:
                    pct = got * 100 / total
                    if pct - last >= 2:
                        last = pct
                        self._progress(key, pct, f"Downloading {label}… {got // 1048576} / {total // 1048576} MB")
        if expected_sha256 and h.hexdigest() != expected_sha256.lower():
            tmp.unlink(missing_ok=True)
            raise InstallError(f"{label} didn't match its known checksum, so CoinBlock Launcher deleted it and "
                               "stopped. The file on GitHub may have been replaced. Use the release page "
                               "only if you trust it.")
        tmp.replace(dest)
        return dest

    # -- emulators --
    def install_runner(self, rt: str) -> str:
        info = catalog.emulator(rt)
        if not info or not info.get("install"):
            raise InstallError("No one-click install for this emulator. Use its download page.")
        key = f"runner:{rt}"
        self._start(key, lambda: self._do_runner(key, rt, info))
        return key

    def _do_runner(self, key: str, rt: str, info: dict[str, Any]) -> dict[str, Any]:
        ins = info["install"]
        url, sha = resolve_download(ins)
        folder = paths.base_dir() / "emulators" / ins["folder"]
        dl = paths.base_dir() / "emulators" / "_downloads" / Path(urllib.parse.urlparse(url).path).name
        self._download(key, url, dl, info["name"], sha)
        self._progress(key, None, "Unpacking…")
        unpack(dl, folder, ins["archive"])
        dl.unlink(missing_ok=True)
        exes = find_exes(folder, info["exe_name"])
        if not exes:
            raise InstallError(f"Unpacked to {folder}, but {info['exe_name']} wasn't found. Use Browse… to pick it.")
        exe = exes[0]
        portable = ins.get("portable")
        if portable:
            kind, name = portable.split(":", 1)
            p = exe.parent / name
            if kind == "dir":
                p.mkdir(exist_ok=True)
            elif not p.exists():
                p.write_text("", encoding="utf-8")
        self._state.update_runner(rt, executable_path=runners.storable(exe))
        msg = f"{info['name']} installed."
        if rt in catalog.NEEDS_VCREDIST:
            with self._vc_lock:  # several emulators may install at once; run the runtime setup once
                if vcredist_missing():
                    try:
                        self._do_vcredist(key)
                        msg += " Visual C++ runtime installed too."
                    except Exception as exc:
                        msg += f" It also needs the Microsoft Visual C++ runtime: {exc}"
        if ins.get("with_cores"):
            cores_dir = exe.parent / "cores"
            done = []
            for name in catalog.CORES:
                try:
                    self._core_into(key, name, cores_dir)
                    done.append(name)
                except Exception as exc:  # keep going; the player can retry per core
                    self._progress(key, None, f"{name}: {exc}")
            msg += f" {len(done)} of {len(catalog.CORES)} cores added."
        return {"message": msg, "path": str(exe)}

    # -- Microsoft VC++ runtime (Dolphin, Cemu, Azahar need it) --
    def install_vcredist(self) -> str:
        key = "vcredist"
        self._start(key, lambda: self._do_vcredist(key))
        return key

    def _do_vcredist(self, key: str) -> dict[str, Any]:
        exe = paths.base_dir() / "emulators" / "_downloads" / "vc_redist.x64.exe"
        self._download(key, VCREDIST_URL, exe, "Microsoft Visual C++ runtime")
        self._progress(key, None, "Installing (Windows will ask for permission)…")
        code = run_elevated(exe, "/install /passive /norestart")
        exe.unlink(missing_ok=True)
        if code not in (0, 1638, 3010):  # ok, newer already installed, reboot needed
            raise InstallError("The Visual C++ installer was cancelled or failed "
                               f"(code {code}). Press Install again to retry.")
        return {"message": "Microsoft Visual C++ runtime installed."}

    # -- libretro cores --
    def install_core(self, name: str, retroarch_exe: Optional[str]) -> str:
        if name not in catalog.CORES:
            raise InstallError("Unknown core.")
        key = f"core:{name}"
        base = Path(retroarch_exe).parent if retroarch_exe else paths.base_dir() / "emulators" / "RetroArch"
        self._start(key, lambda: {"message": f"{name} installed.",
                                  "path": str(self._core_into(key, name, base / "cores"))})
        return key

    def _core_into(self, key: str, name: str, cores_dir: Path) -> Path:
        dl = paths.base_dir() / "emulators" / "_downloads" / (name + ".zip")
        self._download(key, catalog.CORES[name]["url"], dl, name)
        unpack(dl, cores_dir, "zip")
        dl.unlink(missing_ok=True)
        p = cores_dir / name
        if not p.is_file():
            raise InstallError(f"{name} wasn't in the download.")
        self._state.set_core(name, runners.storable(p))
        return p

    # -- native ports --
    def install_port(self, game_id: str, index: int) -> str:
        lst = catalog.ports(game_id)
        if not (0 <= index < len(lst)) or not lst[index].get("install"):
            raise InstallError("No one-click install for this port. Use its release page.")
        key = f"native:{game_id}"
        self._start(key, lambda: self._do_port(key, game_id, lst[index], index))
        return key

    def _do_port(self, key: str, game_id: str, port: dict[str, Any], index: int = 0) -> dict[str, Any]:
        ins = port["install"]
        url, sha = resolve_download(ins)
        if not sha:
            raise InstallError(f"{port['name']} has no pinned checksum, so CoinBlock Launcher won't install it in one "
                               "click. Use its release page instead.")
        folder = paths.base_dir() / "native_ports" / game_id
        fname = urllib.parse.unquote(Path(urllib.parse.urlparse(url).path).name)
        if ins["archive"] in ("file", "installer"):
            dl = folder / fname
            self._download(key, url, dl, port["name"], sha)
            if ins["archive"] == "installer":
                self._progress(key, None, "Opening its setup…")
                try:
                    open_program(dl)
                except OSError as exc:
                    raise InstallError(f"Couldn't open {fname}: {exc}") from exc
                return {"message": f"{port['name']} setup opened. Finish it, then press Browse… and pick its program.",
                        "path": str(dl), "needs_pick": True}
            exes = [dl]
        else:
            dl = paths.base_dir() / "native_ports" / "_downloads" / fname
            self._download(key, url, dl, port["name"], sha)
            self._progress(key, None, "Unpacking…")
            unpack(dl, folder, ins["archive"])
            dl.unlink(missing_ok=True)
            exes = find_exes(folder)
        hint = port.get("exe_hint")
        if hint and len(exes) > 1:
            hinted = [p for p in exes if re.search(hint, p.name, re.I)]
            if hinted:
                exes = hinted[:1]
        configure_port(self._state, game_id, index, port, folder)
        if port.get("build_tool") and self._state.native_override(game_id).get("build_tool_path"):
            return {"message": f"{port['name']} installed. CoinBlock Launcher builds it with your game the first time.",
                    "path": str(folder), "build": True}
        if len(exes) == 1:
            self._state.update_native(game_id, executable_path=runners.storable(exes[0]))
            return {"message": f"{port['name']} installed." + (f" First start: {port['first_run']}" if port.get("first_run") else ""),
                    "path": str(exes[0])}
        return {"message": f"{port['name']} unpacked to native_ports\\{game_id}. It has "
                           f"{len(exes) or 'no'} programs: press Browse… and pick the one that starts the game.",
                "path": str(folder), "needs_pick": True}
