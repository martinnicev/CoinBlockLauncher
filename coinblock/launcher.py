"""Mode resolution (Native-first, emulator fallback), command building,
background setup/recompile steps and game process supervision."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

from . import catalog, paths, runners

Emit = Callable[[dict[str, Any]], None]

IS_WINDOWS = os.name == "nt"
CREATE_NO_WINDOW = 0x08000000  # games, builds and helpers start without a black console window


class LaunchError(Exception):
    pass


# --------------------------------------------------------------------------
# Template handling
# --------------------------------------------------------------------------
def split_template(template: Any) -> list[str]:
    """Templates may be a JSON list (preferred, path-safe) or a single string."""
    if template is None or template == "":
        return []
    if isinstance(template, list):
        return [str(t) for t in template]
    return shlex.split(str(template), posix=True)


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:  # unknown tokens stay visible
        return "{" + key + "}"


def render_args(template: Any, tokens: dict[str, str]) -> list[str]:
    out = []
    for part in split_template(template):
        rendered = part.format_map(_SafeDict(tokens))
        if rendered != "":
            out.append(rendered)
    return out


# --------------------------------------------------------------------------
# Runner availability
# --------------------------------------------------------------------------
def native_info(game: dict[str, Any], state: Any = None) -> dict[str, Any]:
    np_ = runners.effective_native(game, state)  # state=None -> manifest paths only
    configured = bool(np_ and np_.get("executable_path"))
    exe_ok = configured and runners.is_found(np_.get("_exe_source", "none"))
    build_ok = bool(np_.get("build_tool_path")) and runners.is_found(np_.get("_tool_source", "none"))
    return {
        "configured": configured,
        "executable_found": exe_ok,
        "build_tool_found": build_ok,
        "executable_path": np_.get("executable_path", "") if np_ else "",
        "source": np_.get("_exe_source", "none") if np_ else "none",
        "status": (game.get("native_port") or {}).get("status", "placeholder") if np_ else "none",
        "project_hint": (game.get("native_port") or {}).get("project_hint", "") if np_ else "",
    }


def emulator_info(game: dict[str, Any], state: Any = None) -> dict[str, Any]:
    emu = runners.effective_emulator(game, state)
    configured = bool(emu and emu.get("executable_path"))
    exe_ok = configured and runners.is_found(emu.get("_exe_source", "none"))
    core = emu.get("core_path") if emu else None
    core_ok = (not core) or emu.get("_core_source") in ("user", "manifest", "runner_folder")
    return {
        "configured": configured,
        "executable_found": exe_ok,
        "core_found": core_ok,
        "runner_type": emu.get("runner_type", "") if emu else "",
        "executable_path": emu.get("executable_path", "") if emu else "",
        "source": emu.get("_exe_source", "none") if emu else "none",
        "core_name": emu.get("_core_name", "") if emu else "",
    }


def file_info(state: Any, game_id: str) -> Optional[dict[str, Any]]:
    rec = state.game(game_id).get("file")
    if rec and Path(rec.get("path", "")).exists():
        return rec
    return None


def keys_ok(game: dict[str, Any], state: Any) -> bool:
    if not game.get("requires_prod_keys"):
        return True
    k = state.game(game["id"]).get("keys")
    return bool(k and Path(k.get("path", "")).is_file())


def wrong_region_for_port(game: dict[str, Any], state: Any) -> bool:
    """True when the linked dump's file name says it's a region the native port can't read
    (e.g. a Japanese Super Mario 64 with sm64coopdx, which needs the USA ROM)."""
    from .scan import detect_regions, region_fits  # late: scan pulls in ingest
    rec = state.game(game["id"]).get("file") or {}
    name = Path(rec.get("original") or rec.get("path") or "").name
    if not name:
        return False
    port = port_for(game, state)
    return region_fits(detect_regions(name), (port or {}).get("regions")) is False


def resolve_mode(game: dict[str, Any], state: Any) -> str:
    """'native' or 'emulator'. User override wins; otherwise native-first."""
    override = state.game(game["id"]).get("mode")
    nat = native_info(game, state)
    emu = emulator_info(game, state)
    if override in ("native", "emulator"):
        if override == "native" and not nat["configured"]:
            return "emulator"
        if override == "emulator" and not emu["configured"]:
            return "native"
        return override
    prefer_native = state.settings.get("prefer_native", True)
    native_usable = nat["executable_found"] or nat["build_tool_found"]
    if prefer_native and native_usable and not (emu["configured"] and wrong_region_for_port(game, state)):
        return "native"
    if emu["configured"]:
        return "emulator"
    return "native" if nat["configured"] else "emulator"


def compute_status(game: dict[str, Any], state: Any) -> dict[str, Any]:
    gid = game["id"]
    mode = resolve_mode(game, state)
    nat = native_info(game, state)
    emu = emulator_info(game, state)
    linked = file_info(state, gid)
    gstate = state.game(gid)
    if not linked:
        code, label = "needs_file", "NEEDS FILE"
    elif not keys_ok(game, state):
        code, label = "needs_keys", "NEEDS KEYS"
    elif mode == "native":
        if nat["executable_found"]:
            code, label = "ready", "READY"
        elif nat["build_tool_found"]:
            code, label = "needs_setup", "SETUP"
        else:
            code, label = "no_runner", "NO RUNNER"
    else:
        if emu["executable_found"] and emu["core_found"]:
            code, label = "ready", "READY"
        else:
            code, label = "no_runner", "NO RUNNER"
    return {
        "mode": mode,
        "mode_label": "NATIVE" if mode == "native" else "EMULATOR",
        "status": code,
        "status_label": label,
        "linked": bool(linked),
        "file": linked,
        "keys_ok": keys_ok(game, state),
        "native": nat,
        "emulator": emu,
        "bypass_hash_check": bool(gstate.get("bypass_hash_check")),
        "mode_override": gstate.get("mode"),
    }


# --------------------------------------------------------------------------
# Command building
# --------------------------------------------------------------------------
def _tokens(game: dict[str, Any], state: Any, section: dict[str, Any]) -> dict[str, str]:
    gid = game["id"]
    gdir = paths.game_dir(gid)
    rec = state.game(gid).get("file") or {}
    rom = rec.get("path", "")
    keys = (state.game(gid).get("keys") or {}).get("path", "")
    exe = paths.resolve_user_path(section.get("executable_path"))
    core = paths.resolve_user_path(section.get("core_path"))
    mods = paths.resolve_user_path(section.get("mod_folder"))
    saves = gdir / "saves"
    return {
        "rom": rom,
        "rom_dir": str(Path(rom).parent) if rom else "",
        "rom_name": Path(rom).name if rom else "",
        "game_id": gid,
        "game_dir": str(gdir),
        "save_dir": str(saves),
        "keys": keys,
        "keys_dir": str(Path(keys).parent) if keys else "",
        "exe": str(exe) if exe else "",
        "exe_dir": str(exe.parent) if exe else "",
        "core": str(core) if core else "",
        "mod_folder": str(mods) if mods else "",
        "base": str(paths.base_dir()),
    }


def mods_folder(game: dict[str, Any]) -> Path:
    np_ = game.get("native_port") or {}
    p = paths.resolve_user_path(np_.get("mod_folder")) if np_ else None
    return p or (paths.game_dir(game["id"]) / "mods")


def saves_folder(game: dict[str, Any]) -> Path:
    return paths.game_dir(game["id"]) / "saves"


def install_keys(game: dict[str, Any], state: Any, section: dict[str, Any]) -> None:
    """Copy the user's prod.keys to where the runner expects it (if configured)."""
    target_dir = paths.resolve_user_path(section.get("keys_install_dir"))
    k = (state.game(game["id"]).get("keys") or {}).get("path")
    if not (target_dir and k):
        return
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = target_dir / "prod.keys"
    src = Path(k)
    if not dest.exists() or dest.read_bytes() != src.read_bytes():
        shutil.copy2(src, dest)


PLACE_COPY_LIMIT = 512 * 1024 * 1024


def port_for(game: dict[str, Any], state: Any) -> Optional[dict[str, Any]]:
    """The catalog port this game's native slot uses: the player's pick, else the one
    CoinBlock Launcher would install, else the first listed."""
    lst = catalog.ports(game["id"])
    if not lst:
        return None
    idx = state.native_override(game["id"]).get("port_index")
    if not (isinstance(idx, int) and 0 <= idx < len(lst)):
        idx = catalog.best_port(game["id"], allow_unvetted=True)
    return lst[idx if idx is not None else 0]


def place_rom_for_port(game: dict[str, Any], state: Any, section: dict[str, Any]) -> Optional[Path]:
    """Put the linked dump next to the port's exe so the port finds it without the player hunting
    for it: under the fixed name a port looks for (rom_name), or, for ports that pick the game in
    their own file picker (rom_pick), under the dump's own name, since those pickers open in the
    port's folder. A hardlink when the drive allows it, else a copy. Returns the placed file."""
    port = port_for(game, state)
    if not port or not (port.get("rom_name") or port.get("rom_pick")):
        return None
    exe = paths.resolve_user_path(section.get("executable_path"))
    rec = state.game(game["id"]).get("file") or {}
    src = Path(rec.get("path", ""))
    if not exe or not exe.parent.is_dir() or not src.is_file():
        return None
    name = port.get("rom_name") or Path(rec.get("original") or src).name
    dest = exe.parent / name
    try:
        if dest.resolve() == src.resolve():
            return dest
        if dest.exists() and dest.stat().st_size == src.stat().st_size:
            return dest
        dest.unlink(missing_ok=True)
        try:
            os.link(src, dest)
        except OSError:
            if src.stat().st_size > PLACE_COPY_LIMIT:
                return None  # a disc image on another drive: don't fill the disk, the path on the clipboard does it
            shutil.copy2(src, dest)
    except OSError:
        return None
    return dest


def copy_to_clipboard(text: str) -> bool:
    """Windows clipboard via clip.exe (no console window). False elsewhere or on failure."""
    if sys.platform != "win32" or not text:
        return False
    try:
        subprocess.run(["clip"], input=text.encode("utf-16-le"), check=True, timeout=5,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def build_launch_command(game: dict[str, Any], state: Any, mode: Optional[str] = None) -> dict[str, Any]:
    mode = mode or resolve_mode(game, state)
    if not file_info(state, game["id"]):
        raise LaunchError("Link your game file first.")
    if not keys_ok(game, state):
        raise LaunchError("This title needs prod.keys dumped from your own console.")
    if mode == "native":
        section = runners.effective_native(game, state)
        template = section.get("launch_args_template")
        label = "native port"
        where = "Open the game and use 'Native port / recomp' → Browse… to pick it."
    else:
        section = runners.effective_emulator(game, state)
        template = section.get("args_template")
        label = f"emulator ({section.get('runner_type', '?')})"
        where = "Open Emulators & Ports (Settings) and press Browse… to pick it."
    if not section:
        raise LaunchError(f"No {mode} runner is set up for {game['title']}.")
    exe = paths.resolve_user_path(section.get("executable_path"))
    if not exe or not exe.is_file():
        raise LaunchError(f"{label.capitalize()} not set or not found:\n  {exe or '(not set)'}\n{where}")
    if mode == "emulator" and section.get("core_path"):
        core = paths.resolve_user_path(section["core_path"])
        if not core or not core.is_file():
            raise LaunchError(f"RetroArch core not found:\n  {core}\n{where}")
    tokens = _tokens(game, state, section)
    argv = [str(exe)] + render_args(template, tokens)
    cwd = paths.resolve_user_path(section.get("working_dir")) or exe.parent
    return {"argv": argv, "cwd": str(cwd), "mode": mode, "section": section}


def build_setup_command(game: dict[str, Any], state: Any) -> dict[str, Any]:
    section = runners.effective_native(game, state)
    tool = paths.resolve_user_path(section.get("build_tool_path"))
    if not tool or not tool.is_file():
        raise LaunchError(f"Native build/setup tool not set or not found:\n  {tool or '(not set)'}\n"
                          "Open the game and use 'Native port / recomp' → Build tool → Browse….")
    if not file_info(state, game["id"]):
        raise LaunchError("Link your game file first - the setup step needs it.")
    tokens = _tokens(game, state, section)
    argv = [str(tool)] + render_args(section.get("build_args_template"), tokens)
    # .bat/.cmd tools need cmd.exe
    if IS_WINDOWS and tool.suffix.lower() in (".bat", ".cmd"):
        argv = ["cmd.exe", "/c"] + argv
    elif tool.suffix.lower() == ".py":
        argv = [sys.executable if not getattr(sys, "frozen", False) else "python"] + argv
    cwd = paths.resolve_user_path(section.get("working_dir")) or tool.parent
    return {"argv": argv, "cwd": str(cwd)}


# --------------------------------------------------------------------------
# Process supervision
# --------------------------------------------------------------------------
class ProcessManager:
    """Runs one game at a time and background setup jobs with live logs."""

    def __init__(self, emit: Emit,
                 on_game_start: Optional[Callable[[], None]] = None,
                 on_game_exit: Optional[Callable[[], None]] = None):
        self.emit = emit
        self.on_game_start = on_game_start
        self.on_game_exit = on_game_exit
        self.game_proc: Optional[subprocess.Popen] = None
        self.game_id: Optional[str] = None
        self.builds: dict[str, subprocess.Popen] = {}
        self._lock = threading.Lock()

    # ---- games ----
    def running(self) -> Optional[str]:
        with self._lock:
            if self.game_proc and self.game_proc.poll() is None:
                return self.game_id
            return None

    def launch(self, game: dict[str, Any], cmd: dict[str, Any]) -> None:
        if self.running():
            raise LaunchError(f"{self.game_id} is already running.")
        log_path = paths.logs_dir() / f"{game['id']}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        logf = open(log_path, "w", encoding="utf-8", errors="replace")
        logf.write("> " + subprocess.list2cmdline(cmd["argv"]) + "\n\n")
        logf.flush()
        try:
            # No console window: output goes to the log. Game windows still show normally.
            # cmd["env"]: extra controller mappings (controllers.launch_env); None = inherit
            proc = subprocess.Popen(cmd["argv"], cwd=cmd["cwd"], stdout=logf, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, env=cmd.get("env"),
                                    creationflags=CREATE_NO_WINDOW if IS_WINDOWS else 0)
        except OSError as exc:
            logf.close()
            raise LaunchError(f"Could not start: {exc}") from exc
        with self._lock:
            self.game_proc, self.game_id = proc, game["id"]
        self.emit({"type": "game_started", "game_id": game["id"], "mode": cmd["mode"]})
        if self.on_game_start:
            try:
                self.on_game_start()
            except Exception:
                pass
        started = time.monotonic()

        def watch() -> None:
            code = proc.wait()
            logf.close()
            with self._lock:
                self.game_proc, self.game_id = None, None
            tail = ""
            try:
                lines = [ln.strip() for ln in log_path.read_text(encoding="utf-8", errors="replace").splitlines()[1:]
                         if ln.strip()]
                tail = " | ".join(lines[-2:])[:300]
            except OSError:
                pass
            self.emit({"type": "game_exited", "game_id": game["id"], "code": code,
                       "seconds": round(time.monotonic() - started), "log": str(log_path), "tail": tail})
            if self.on_game_exit:
                try:
                    self.on_game_exit()
                except Exception:
                    pass

        threading.Thread(target=watch, name=f"watch-{game['id']}", daemon=True).start()

    def stop_game(self) -> bool:
        with self._lock:
            proc = self.game_proc
        if proc and proc.poll() is None:
            proc.terminate()
            return True
        return False

    # ---- background native setup / recompile ----
    def build_running(self, game_id: str) -> bool:
        p = self.builds.get(game_id)
        return bool(p and p.poll() is None)

    def run_setup(self, game: dict[str, Any], cmd: dict[str, Any],
                  on_done: Optional[Callable[[int], None]] = None) -> None:
        gid = game["id"]
        if self.build_running(gid):
            raise LaunchError("Setup is already running for this game.")
        flags = CREATE_NO_WINDOW if IS_WINDOWS else 0
        try:
            proc = subprocess.Popen(cmd["argv"], cwd=cmd["cwd"], stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                    text=True, encoding="utf-8", errors="replace",
                                    bufsize=1, creationflags=flags)
        except OSError as exc:
            raise LaunchError(f"Could not start setup tool: {exc}") from exc
        self.builds[gid] = proc
        log_path = paths.logs_dir() / f"{gid}.setup.log"
        self.emit({"type": "build_log", "game_id": gid,
                   "line": "> " + subprocess.list2cmdline(cmd["argv"])})

        def pump() -> None:
            with open(log_path, "w", encoding="utf-8") as logf:
                assert proc.stdout is not None
                for line in proc.stdout:
                    line = line.rstrip("\r\n")
                    logf.write(line + "\n")
                    self.emit({"type": "build_log", "game_id": gid, "line": line})
                proc.stdout.close()
            code = proc.wait()
            self.builds.pop(gid, None)
            if on_done:
                on_done(code)
            self.emit({"type": "build_done", "game_id": gid, "code": code, "log": str(log_path)})

        threading.Thread(target=pump, name=f"setup-{gid}", daemon=True).start()

    def cancel_setup(self, game_id: str) -> bool:
        p = self.builds.get(game_id)
        if p and p.poll() is None:
            p.terminate()
            return True
        return False


def open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if IS_WINDOWS:
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
