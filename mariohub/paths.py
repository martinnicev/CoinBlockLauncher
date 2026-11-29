"""Path resolution for MarioHub.

Two kinds of files:

* **User data** (manifest/, native_ports/, emulators/, user_files/) lives NEXT
  TO MarioHub.exe (sys.executable), or next to main.py when running from
  source. It is never inside the compiled executable, so replacing
  MarioHub.exe never touches saves, configs, settings or linked game files.

* **Bundled read-only resources** (ui/, the DEFAULT manifest and the small
  README.txt files for the data folders) are packed into the exe by
  PyInstaller and resolved through sys._MEIPASS when frozen.

On first run (no manifest/games_manifest.json next to the exe) the bundled
default manifest is copied out and the empty data folders are created, so a
player only ever needs MarioHub.exe.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

USER_DATA_DIRS = ("manifest", "native_ports", "emulators", "user_files")

# name of the folder a portable "onedir" build is copied into by build_exe.bat
ONEDIR_APP_FOLDER = "mariohub_app"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _source_root() -> Path:
    return Path(__file__).resolve().parent.parent


def exe_dir() -> Path:
    """Folder that contains MarioHub.exe (frozen) or main.py (source)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return _source_root()


def base_dir() -> Path:
    """Folder that holds the user data folders.

    * MARIOHUB_HOME overrides everything (tests, libraries on another drive).
    * Frozen onefile: the folder containing MarioHub.exe.
    * Frozen onedir build (MarioHub_app\\MarioHub.exe started via MarioHub.bat):
      the parent of MarioHub_app\\, which is where build_exe.bat keeps the data.
    * Source: the project folder (next to main.py).
    """
    override = os.environ.get("MARIOHUB_HOME")
    if override:
        return Path(os.path.expanduser(os.path.expandvars(override))).resolve()
    if is_frozen():
        d = exe_dir()
        if d.name.lower() == ONEDIR_APP_FOLDER and not (d / "manifest").exists():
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
    """MarioHub's own state + logs (inside user_files so it survives exe updates)."""
    return user_files_dir() / "_mariohub"


def state_path() -> Path:
    return internal_dir() / "state.json"


def logs_dir() -> Path:
    return internal_dir() / "logs"


def ensure_layout() -> dict[str, bool]:
    """Create the data folders and seed first-run files. Never overwrites.

    Returns {"manifest_created": bool} so callers can tell a first run apart.
    """
    root = base_dir()
    for name in USER_DATA_DIRS:
        (root / name).mkdir(parents=True, exist_ok=True)
    internal_dir().mkdir(parents=True, exist_ok=True)
    logs_dir().mkdir(parents=True, exist_ok=True)

    created = False
    target = manifest_path()
    if not target.exists():
        src = bundled_manifest_path()
        if src is not None and src.resolve() != target.resolve():
            shutil.copyfile(src, target)
            created = True
    for name in ("native_ports", "emulators", "user_files"):
        dest = root / name / "README.txt"
        if not dest.exists():
            src = bundled_data_readme(name)
            if src is not None and src.resolve() != dest.resolve():
                try:
                    shutil.copyfile(src, dest)
                except OSError:
                    pass
    return {"manifest_created": created}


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
