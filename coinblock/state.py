"""Per-user state (linked files, chosen mode, settings, picked tools).

Stored in user_files/_coinblock/state.json - outside the exe, so it survives
updates. Writes are atomic (temp file + replace). The manifest is never
written: everything the player sets up from the UI lives here.

Layout:
  settings   global switches (DEFAULT_SETTINGS)
  games      per game: file, keys, mode, bypass_hash_check, native (overrides)
  runners    per emulator runner_type: {"executable_path", "args_template"}
  cores      per libretro core file name: {"path"}
  controllers per pad SDL GUID: {"name", "bindings"} from the controller wizard
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from . import paths

DEFAULT_SETTINGS: dict[str, Any] = {
    "bypass_hash_check": False,       # global: accept dumps whose hash doesn't match
    "link_mode": "auto",              # auto | copy | hardlink | reference
    "copy_size_limit_mb": 1024,       # auto mode: copy files smaller than this
    "hide_launcher_while_playing": True,
    "prefer_native": True,
    "setup_complete": False,          # first-run wizard finished or skipped
    "show_advanced": False,           # paths, arguments, hashes and folders; off = simple mode
    "download_covers": True,          # fetch box art from libretro-thumbnails (never shipped)
    "theme": "dark",                  # dark (underground) | light (overworld) | system
    "library_filters": None,          # last installed/series/console filters
    "check_updates": True,            # ask GitHub for a newer CoinBlock Launcher on start
    "hide_unreviewed_ports": False,   # hide community ports CoinBlock Launcher hasn't reviewed (vetted: false)
    "acknowledged_ports": [],         # repos of unreviewed ports the player said "I understand" to
}

SECTIONS = ("games", "runners", "cores", "controllers")


class State:
    def __init__(self, path: Path | None = None):
        self.path = path or paths.state_path()
        self._lock = threading.RLock()
        self.data: dict[str, Any] = {"settings": dict(DEFAULT_SETTINGS), "games": {}, "runners": {}, "cores": {}, "controllers": {}}
        self.load()

    def load(self) -> None:
        with self._lock:
            if self.path.exists():
                try:
                    loaded = json.loads(self.path.read_text(encoding="utf-8"))
                    settings = dict(DEFAULT_SETTINGS)
                    settings.update(loaded.get("settings", {}))
                    self.data = {"settings": settings}
                    for sec in SECTIONS:
                        val = loaded.get(sec, {})
                        self.data[sec] = val if isinstance(val, dict) else {}
                except (json.JSONDecodeError, OSError):
                    # keep a copy of the broken file instead of silently losing it
                    try:
                        self.path.replace(self.path.with_suffix(".broken.json"))
                    except OSError:
                        pass

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)

    # ---- settings ----
    @property
    def settings(self) -> dict[str, Any]:
        return self.data["settings"]

    def update_settings(self, changes: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            for k, v in changes.items():
                if k in DEFAULT_SETTINGS:
                    self.data["settings"][k] = v
            self.save()
            return self.settings

    # ---- games ----
    def game(self, game_id: str) -> dict[str, Any]:
        with self._lock:
            return self.data["games"].setdefault(game_id, {})

    def update_game(self, game_id: str, **changes: Any) -> dict[str, Any]:
        with self._lock:
            g = self.data["games"].setdefault(game_id, {})
            for k, v in changes.items():
                if v is None:
                    g.pop(k, None)
                else:
                    g[k] = v
            self.save()
            return g

    def clear_game(self, game_id: str) -> None:
        with self._lock:
            self.data["games"].pop(game_id, None)
            self.save()

    # ---- emulator runners / libretro cores picked in the UI ----
    def runner(self, runner_type: str) -> dict[str, Any]:
        with self._lock:
            return dict(self.data["runners"].get(runner_type) or {})

    def update_runner(self, runner_type: str, **changes: Any) -> dict[str, Any]:
        """Set fields for a runner; a value of None removes that field."""
        with self._lock:
            r = self.data["runners"].setdefault(runner_type, {})
            for k, v in changes.items():
                if v is None:
                    r.pop(k, None)
                else:
                    r[k] = v
            if not r:
                self.data["runners"].pop(runner_type, None)
            self.save()
            return dict(r)

    def core(self, core_name: str) -> dict[str, Any]:
        with self._lock:
            return dict(self.data["cores"].get(core_name) or {})

    def set_core(self, core_name: str, path: Any) -> None:
        with self._lock:
            if path:
                self.data["cores"][core_name] = {"path": str(path)}
            else:
                self.data["cores"].pop(core_name, None)
            self.save()

    # ---- per-game native port overrides ----
    def native_override(self, game_id: str) -> dict[str, Any]:
        with self._lock:
            return dict(self.data["games"].get(game_id, {}).get("native") or {})

    def update_native(self, game_id: str, **changes: Any) -> dict[str, Any]:
        with self._lock:
            g = self.data["games"].setdefault(game_id, {})
            n = g.setdefault("native", {})
            for k, v in changes.items():
                if v is None:
                    n.pop(k, None)
                else:
                    n[k] = v
            if not n:
                g.pop("native", None)
            self.save()
            return dict(n)

    # ---- non-standard controllers mapped in the app (see controllers.py) ----
    def controllers(self) -> dict[str, Any]:
        with self._lock:
            return {k: dict(v) for k, v in self.data["controllers"].items() if isinstance(v, dict)}

    def set_controller(self, guid: str, record: dict[str, Any] | None) -> None:
        with self._lock:
            guid = (guid or "").lower()
            if record:
                self.data["controllers"][guid] = record
            else:
                self.data["controllers"].pop(guid, None)
            self.save()
