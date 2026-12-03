"""Path resolution for CoinBlock Launcher.

Two kinds of files:

* **User data** (manifest/, native_ports/, emulators/, user_files/) lives NEXT
  TO CoinBlockLauncher.exe (sys.executable) in the portable zip, or next to main.py
  when running from source. The installer build (CoinBlockLauncher-Setup.exe) puts a
  marker file, CoinBlockLauncher.installed, next to the exe; then the data lives in
  %LOCALAPPDATA%\\CoinBlock Launcher instead, because the program folder is replaced
  on every update. It is never inside the compiled executable, so replacing the
  exe never touches saves, configs, settings or linked game files. A
  CoinBlockLauncher.exe dropped into an old MarioHub folder keeps using it (back-compat).

* **Bundled read-only resources** (ui/, the DEFAULT manifest and the small
  README.txt files for the data folders) are packed into the exe by
  PyInstaller and resolved through sys._MEIPASS when frozen.

On first run (no manifest/games_manifest.json next to the exe) the bundled
default manifest is copied out and the empty data folders are created, so a
player only ever needs CoinBlockLauncher.exe.

Back-compat: names from before the rename (MarioHub) still work: MARIOHUB_HOME, the
MarioHub_app onedir folder and user_files/_mariohub, which is moved to
user_files/_coinblock on the first start (or read in place if it can't be).
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

USER_DATA_DIRS = ("manifest", "native_ports", "emulators", "user_files")

# name of the folder a portable "onedir" build is copied into by build_exe.bat
ONEDIR_APP_FOLDER = "coinblocklauncher_app"
# back-compat: names from before the rename to CoinBlock Launcher (still read)
LEGACY_ONEDIR_APP_FOLDERS = ("mariohub_app",)
INTERNAL_FOLDER = "_coinblock"
LEGACY_INTERNAL_FOLDER = "_mariohub"
HOME_ENV = "COINBLOCK_HOME"
# the installer writes this file next to CoinBlockLauncher.exe; the portable zip has none
INSTALLED_MARKER = "CoinBlockLauncher.installed"
INSTALLED_DATA_FOLDER = "CoinBlock Launcher"   # under %LOCALAPPDATA%
LEGACY_HOME_ENV = "MARIOHUB_HOME"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _source_root() -> Path:
    return Path(__file__).resolve().parent.parent


def exe_dir() -> Path:
    """Folder that contains CoinBlockLauncher.exe (frozen) or main.py (source)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return _source_root()


def is_installed() -> bool:
    """True for the Setup.exe build (marker file next to the exe), False for the portable zip."""
    return is_frozen() and (exe_dir() / INSTALLED_MARKER).is_file()


def installed_data_dir() -> Path:
    """%LOCALAPPDATA%\\CoinBlock Launcher: where an installed copy keeps manifest/, emulators/, user_files/..."""
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return Path(local) / INSTALLED_DATA_FOLDER


def install_mode() -> str:
    """installed (Setup.exe), portable (the zip's single exe), folder (a local onedir build) or source."""
    if not is_frozen():
        return "source"
    if is_installed():
        return "installed"
    if exe_dir().name.lower() in (ONEDIR_APP_FOLDER, *LEGACY_ONEDIR_APP_FOLDERS):
        return "folder"
    return "portable"


def base_dir() -> Path:
    """Folder that holds the user data folders.

    * COINBLOCK_HOME (or the older MARIOHUB_HOME) overrides everything (tests,
      libraries on another drive).
    * Installed with CoinBlockLauncher-Setup.exe: %LOCALAPPDATA%\\CoinBlock Launcher.
    * Frozen onefile: the folder containing CoinBlockLauncher.exe.
    * Frozen onedir build (CoinBlockLauncher_app\\CoinBlockLauncher.exe started via
      CoinBlockLauncher.bat; MarioHub_app from older builds too): the parent of
      that folder, which is where build_exe.bat keeps the data.
    * Source: the project folder (next to main.py).
    """
    override = os.environ.get(HOME_ENV) or os.environ.get(LEGACY_HOME_ENV)
    if override:
        return Path(os.path.expanduser(os.path.expandvars(override))).resolve()
    if is_installed():
        return installed_data_dir()
    if is_frozen():
        d = exe_dir()
        if d.name.lower() in (ONEDIR_APP_FOLDER, *LEGACY_ONEDIR_APP_FOLDERS) and not (d / "manifest").exists():
            return d.parent
        return d
    return _source_root()


def resource_dir() -> Path:
    """Folder that holds bundled read-only resources (ui/, default manifest)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return _source_root()


def ui_dir() -> Path:
    return resource_dir() / "ui"


def manifest_path() -> Path:
    return base_dir() / "manifest" / "games_manifest.json"


def bundled_manifest_path() -> Path | None:
    """The default manifest shipped inside the exe.

    build_exe.bat bundles it as default_manifest/games_manifest.json. When
    running from source the project's own manifest/ copy is the default.
    """
    res = resource_dir()
    for cand in (res / "default_manifest" / "games_manifest.json",
                 res / "manifest" / "games_manifest.json"):
        if cand.is_file():
            return cand
    return None


def bundled_data_readme(folder: str) -> Path | None:
    """README.txt for a data folder, bundled as default_data/<folder>/README.txt."""
    res = resource_dir()
    for cand in (res / "default_data" / folder / "README.txt", res / folder / "README.txt"):
        if cand.is_file():
            return cand
    return None


def user_files_dir() -> Path:
    return base_dir() / "user_files"


def game_dir(game_id: str) -> Path:
    safe = "".join(c for c in game_id if c.isalnum() or c in "-_")
    if not safe:
        raise ValueError("invalid game id")
    return user_files_dir() / safe


def internal_dir() -> Path:
    """The launcher's own state, logs and cover cache (inside user_files so it survives exe updates).

    user_files/_coinblock. A library from before the rename keeps user_files/_mariohub
    until ensure_layout() moves it; if that move failed, the old folder is used as is."""
    uf = user_files_dir()
    new, old = uf / INTERNAL_FOLDER, uf / LEGACY_INTERNAL_FOLDER
    if not new.exists() and old.is_dir():
        return old
    return new


def migrate_internal_dir() -> bool:
    """Move user_files/_mariohub (MarioHub 1.11 and older) to user_files/_coinblock.

    Returns True when it moved. Never deletes anything: if both exist, or the move
    fails (folder in use, read-only), the old folder stays and internal_dir() reads it."""
    uf = user_files_dir()
    new, old = uf / INTERNAL_FOLDER, uf / LEGACY_INTERNAL_FOLDER
    if new.exists() or not old.is_dir():
        return False
    try:
        os.replace(old, new)
        return True
    except OSError:
        return False


def state_path() -> Path:
    return internal_dir() / "state.json"


def logs_dir() -> Path:
    """Per-game logs (game output, setup steps)."""
    return internal_dir() / "logs"


def app_logs_dir() -> Path:
    """CoinBlock Launcher's own rotating log and crash notes: user_files/logs."""
    return user_files_dir() / "logs"


def ensure_layout() -> dict[str, bool]:
    """Create the data folders and seed first-run files. Never overwrites.

    Returns {"manifest_created": bool, "manifest_added": [game ids]} so callers can
    tell a first run apart and say which games an update brought in.
    """
    root = base_dir()
    for name in USER_DATA_DIRS:
        (root / name).mkdir(parents=True, exist_ok=True)
    migrate_internal_dir()
    internal_dir().mkdir(parents=True, exist_ok=True)
    logs_dir().mkdir(parents=True, exist_ok=True)

    created = False
    target = manifest_path()
    if not target.exists():
        src = bundled_manifest_path()
        if src is not None and src.resolve() != target.resolve():
            shutil.copyfile(src, target)
            created = True
    added = [] if created else upgrade_manifest(target)
    for name in ("native_ports", "emulators", "user_files"):
        dest = root / name / "README.txt"
        if not dest.exists():
            src = bundled_data_readme(name)
            if src is not None and src.resolve() != dest.resolve():
                try:
                    shutil.copyfile(src, dest)
                except OSError:
                    pass
    return {"manifest_created": created, "manifest_added": added}


def upgrade_manifest(target: Path) -> list[str]:
    """Add games a newer bundled manifest brings (see manifest.merge_new_games).

    The player's file is backed up once per upgrade and replaced atomically. Any
    problem (unreadable JSON, read-only folder) leaves it exactly as it was."""
    import json

    from .manifest import merge_new_games, validate  # late import: manifest imports paths

    src = bundled_manifest_path()
    if src is None or not target.exists() or src.resolve() == target.resolve():
        return []
    try:
        user = json.loads(target.read_text(encoding="utf-8"))
        bundled = json.loads(src.read_text(encoding="utf-8"))
        if validate(user):  # a broken manifest is the player's to fix; the app shows the error
            return []
        merged, added = merge_new_games(user, bundled)
        if merged == user:
            return []
        backup = target.with_name("games_manifest.before-update.json")
        shutil.copyfile(target, backup)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, target)
        return added
    except (OSError, ValueError, TypeError, AttributeError):
        return []


def resolve_user_path(value: str | None) -> Path | None:
    """Resolve a manifest or user-picked path. Relative paths are relative to base_dir().

    Absolute paths (e.g. a user-picked C:\\Emulators\\Dolphin\\Dolphin.exe) are
    kept as they are. Environment variables (%APPDATA%, $HOME) and ~ are
    expanded so a manifest can point at e.g. %APPDATA%\\Ryujinx\\system.
    """
    if not value:
        return None
    expanded = os.path.expanduser(os.path.expandvars(str(value)))
    p = Path(expanded)
    if not p.is_absolute():
        p = base_dir() / p
    return p
