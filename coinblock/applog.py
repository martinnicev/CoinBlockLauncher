"""CoinBlock Launcher's own log, crash notes and the "Copy diagnostics" text.

* user_files/logs/coinblock.log, rotated at about 1 MB with 3 old copies kept.
* Unhandled exceptions (main thread, other threads, and JavaScript errors the UI forwards)
  are written to it.
* A small running.flag file exists while the app is open. If it is still there on the next
  start, the app didn't close normally (crash, killed, power cut), and the UI offers to copy
  diagnostics.
* diagnostics() builds a text to paste into an issue, with the user's own folder replaced by
  %USERPROFILE%, so no Windows user name is shared.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
import platform
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional

from . import APP_NAME, __version__, paths

LOG_NAME = "coinblock.log"
MAX_BYTES = 1_000_000
BACKUPS = 3
RUNNING_FLAG = "running.flag"
CRASH_NOTE = "last_crash.json"
LOGGER = "coinblock"

log = logging.getLogger(LOGGER)
_handler: Optional[logging.Handler] = None
_hooks_installed = False


def log_dir() -> Path:
    return paths.app_logs_dir()


def log_path() -> Path:
    return log_dir() / LOG_NAME


def setup(folder: Optional[Path] = None, install_hooks: bool = True) -> Path:
    """Start logging to folder/coinblock.log (rotating). Safe to call twice."""
    global _handler
    folder = Path(folder) if folder else log_dir()
    folder.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    if _handler is not None:
        root.removeHandler(_handler)
        _handler.close()
    h = logging.handlers.RotatingFileHandler(folder / LOG_NAME, maxBytes=MAX_BYTES, backupCount=BACKUPS,
                                             encoding="utf-8", delay=True)
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s"))
    root.addHandler(h)
    if root.level == logging.WARNING or root.level == logging.NOTSET:
        root.setLevel(logging.INFO)
    _handler = h
    if install_hooks:
        _install_hooks(folder)
    return folder / LOG_NAME


def shutdown() -> None:
    global _handler
    if _handler is not None:
        logging.getLogger().removeHandler(_handler)
        _handler.close()
        _handler = None


def _write_crash_note(folder: Path, kind: str, text: str) -> None:
    try:
        (folder / CRASH_NOTE).write_text(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "kind": kind,
                                                     "version": __version__, "error": text[-2000:]}),
                                         encoding="utf-8")
    except OSError:
        pass


def _install_hooks(folder: Path) -> None:
    global _hooks_installed
    if _hooks_installed:
        return
    _hooks_installed = True
    prev_sys, prev_thread = sys.excepthook, threading.excepthook

    def on_exception(etype, value, tb):
        if not issubclass(etype, KeyboardInterrupt):
            log.critical("Unhandled exception", exc_info=(etype, value, tb))
            _write_crash_note(folder, "python", f"{etype.__name__}: {value}")
        prev_sys(etype, value, tb)

    def on_thread_exception(args):
        if args.exc_type is not SystemExit:
            name = args.thread.name if args.thread else "?"
            log.critical("Unhandled exception in thread %s", name,
                         exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
        prev_thread(args)

    sys.excepthook = on_exception
    threading.excepthook = on_thread_exception


def log_js_error(info: Any) -> None:
    """window.onerror / unhandledrejection from the UI."""
    if not isinstance(info, dict):
        info = {"message": str(info)}
    msg = str(info.get("message") or "")[:1000]
    where = f"{info.get('source') or ''}:{info.get('line') or ''}:{info.get('column') or ''}"
    stack = str(info.get("stack") or "")[:4000]
    log.error("JS error: %s at %s%s", msg, where, ("\n" + stack) if stack else "")


# ------------------------------------------------------------------ crash detection
def start_session(folder: Optional[Path] = None) -> dict[str, Any]:
    """Call once at start. Returns {"crashed": bool, "note": {...}} about the previous run."""
    folder = Path(folder) if folder else log_dir()
    folder.mkdir(parents=True, exist_ok=True)
    flag, note_path = folder / RUNNING_FLAG, folder / CRASH_NOTE
    note: dict[str, Any] = {}
    if note_path.is_file():
        try:
            note = json.loads(note_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            note = {"kind": "python"}
    crashed = bool(note) or flag.is_file()
    if flag.is_file() and not note:
        note = {"kind": "unclean_exit"}
    try:
        flag.write_text(json.dumps({"pid": os.getpid(), "started": time.strftime("%Y-%m-%d %H:%M:%S"),
                                    "version": __version__}), encoding="utf-8")
    except OSError:
        pass
    log.info("%s %s started (%s)", APP_NAME, __version__, paths.install_mode())
    if crashed:
        log.warning("The previous run didn't end normally (%s)", note.get("kind"))
    return {"crashed": crashed, "note": note}


def end_session(folder: Optional[Path] = None) -> None:
    folder = Path(folder) if folder else log_dir()
    try:
        (folder / RUNNING_FLAG).unlink(missing_ok=True)
    except OSError:
        pass
    log.info("closed normally")


def clear_crash_note(folder: Optional[Path] = None) -> None:
    folder = Path(folder) if folder else log_dir()
    try:
        (folder / CRASH_NOTE).unlink(missing_ok=True)
    except OSError:
        pass


# ------------------------------------------------------------------ diagnostics
_USERS_RX = re.compile(r"(?i)\b[a-z]:(?:\\\\|\\|/)+users(?:\\\\|\\|/)+[^\\/\s\"'<>|:*?]+")


def redact(text: str, home: Optional[str] = None) -> str:
    """Replace the user's own folder (C:\\Users\\Name, also with / or JSON-escaped \\\\) by %USERPROFILE%."""
    homes = [h for h in {home, os.environ.get("USERPROFILE"), os.path.expanduser("~")} if h and len(h) > 3]
    out = text
    for h in sorted(homes, key=len, reverse=True):
        variants = {h, h.replace("\\", "/"), h.replace("\\", "\\\\"), h.replace("/", "\\")}
        for v in sorted(variants, key=len, reverse=True):
            out = re.sub(re.escape(v) + r"(?![A-Za-z0-9_.-])", "%USERPROFILE%", out, flags=re.I)
    return _USERS_RX.sub("%USERPROFILE%", out)


def tail(n: int = 200, folder: Optional[Path] = None) -> list[str]:
    """Last n lines of the log, reaching into the rotated copy when the current one is short."""
    folder = Path(folder) if folder else log_dir()
    lines: list[str] = []
    for p in (folder / f"{LOG_NAME}.1", folder / LOG_NAME):
        try:
            lines += p.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            pass
    return lines[-n:]


def windows_version() -> str:
    if sys.platform == "win32":
        try:
            v = sys.getwindowsversion()  # type: ignore[attr-defined]
            name = "Windows 11" if v.major == 10 and v.build >= 22000 else f"Windows {platform.release()}"
            return f"{name} (build {v.build}, {platform.version()}, {platform.machine()})"
        except Exception:
            pass
    return f"{platform.system()} {platform.release()} ({platform.machine()})"


def diagnostics(info: dict[str, Any], folder: Optional[Path] = None, lines: int = 200) -> str:
    """The text Settings > Copy diagnostics puts on the clipboard (user paths redacted)."""
    pads = info.get("pads") or []
    found = info.get("runners") or []
    parts = [
        f"{APP_NAME} {__version__} ({info.get('mode') or paths.install_mode()})",
        f"System: {windows_version()}",
        f"Python: {platform.python_version()}",
        f"Data folder: {info.get('data_folder') or paths.base_dir()}",
        f"Controllers seen: {', '.join(pads) if pads else 'none'}",
        f"Emulators / ports found: {', '.join(found) if found else 'none'}",
    ]
    if info.get("crash"):
        parts.append(f"Last run: didn't end normally ({info['crash']})")
    parts += ["", f"--- last {lines} log lines ---", *tail(lines, folder)]
    return redact("\n".join(str(p) for p in parts) + "\n")
