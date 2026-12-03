"""The Python <-> JavaScript bridge exposed to the UI as window.pywebview.api.

Every public method here is callable from JS and returns JSON-serialisable
data. Long work (hashing, copying, setup/recompile steps, game processes)
runs on background threads and reports back through push events
(window.CoinBlock.onEvent in ui/app.js), so the UI never blocks.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import threading
from pathlib import Path
from typing import Any, Callable, Optional

from . import (__version__, applog, autoconfig, catalog, controllers, covers, installer, launcher, paths, runners, scan,
               sysfiles, updater)
from .ingest import IngestError, IngestManager, ingest_keys
from .manifest import ERA_GROUPS, SERIES, Manifest, ManifestError, load
from .state import State

COVER_NAMES = ("cover.png", "cover.jpg", "cover.jpeg", "cover.webp")
log = logging.getLogger("coinblock.api")


class Api:
    def __init__(self, emit_js: Optional[Callable[[str], None]] = None,
                 session: Optional[dict[str, Any]] = None, after_update: Optional[dict[str, Any]] = None):
        layout = paths.ensure_layout()
        self._session = dict(session or {"crashed": False})   # applog.start_session(): did the last run crash?
        self._after_update = after_update                     # the update helper's result, after a restart
        self._update_info: Optional[dict[str, Any]] = None    # newest release, when it's newer
        self._update_plan: Optional[dict[str, Any]] = None    # staged (downloaded + verified) update
        self._update_busy = False
        self._restart_requested = False
        self._first_run = layout.get("manifest_created", False)
        self._new_games = list(layout.get("manifest_added") or [])  # games an update just added
        self._window = None
        self._emit_js = emit_js
        self._state = State()
        self._manifest: Optional[Manifest] = None
        self._manifest_error = ""
        self._drop_target: Optional[str] = None
        self._lock = threading.Lock()
        self._ingest = IngestManager(self._state, self._emit)
        self._installs = installer.InstallManager(self._state, self._on_install_event)
        self._procs = launcher.ProcessManager(self._emit, self._on_game_start, self._on_game_exit)
        self._pads = controllers.PadService(self._on_pad_mapped)
        self._covers = covers.CoverFetcher(self._emit)
        self._load_manifest()

    # ------------------------------------------------------------------ infra
    def _attach_window(self, window: Any) -> None:
        self._window = window

    def _emit(self, event: dict[str, Any]) -> None:
        if event.get("type") in ("build_done", "game_exited") and event.get("game_id"):
            try:
                built = installer.switch_to_built(self._state, event["game_id"])
            except OSError:
                built = None
            if built is not None:
                event["switched_to"] = str(built)
        payload = json.dumps(event)
        if self._emit_js:
            self._emit_js(payload)
            return
        w = self._window
        if w is not None:
            try:
                w.evaluate_js(f"window.CoinBlock && window.CoinBlock.onEvent({payload})")
            except Exception:
                pass

    def _load_manifest(self) -> None:
        try:
            self._manifest = load()
            self._manifest_error = ""
        except ManifestError as exc:
            self._manifest = None
            self._manifest_error = str(exc)

    def _game(self, game_id: str) -> dict[str, Any]:
        if not self._manifest:
            raise KeyError("manifest not loaded")
        return self._manifest.get(game_id)

    def _on_game_start(self) -> None:
        if self._window and self._state.settings.get("hide_launcher_while_playing", True):
            try:
                self._window.hide()
            except Exception:
                try:
                    self._window.minimize()
                except Exception:
                    pass

    def _on_game_exit(self) -> None:
        if self._window:
            for fn in ("show", "restore"):
                try:
                    getattr(self._window, fn)()
                except Exception:
                    pass
            # nudge focus back to the launcher
            try:
                self._window.on_top = True
                self._window.on_top = False
            except Exception:
                pass

    @staticmethod
    def _ok(**data: Any) -> dict[str, Any]:
        return {"ok": True, **data}

    @staticmethod
    def _err(message: str) -> dict[str, Any]:
        return {"ok": False, "error": message}

    # --------------------------------------------------------------- library
    def get_library(self) -> dict[str, Any]:
        if not self._manifest:
            return {"ok": False, "error": self._manifest_error, "games": [], "eras": ERA_GROUPS}
        games = []
        for g in self._manifest.games:
            st = launcher.compute_status(g, self._state)
            games.append({
                "id": g["id"],
                "title": g["title"],
                "platform": g["platform"],
                "era_group": g["era_group"],
                "era_label": ERA_GROUPS.get(g["era_group"], g["era_group"]),
                "series": g.get("series") or "mario",
                "series_label": SERIES.get(g.get("series") or "mario", "Super Mario"),
                "cover_source": bool(covers.candidate_urls(g.get("cover_art"))),
                "release_year": g["release_year"],
                "accepted_extensions": g["accepted_extensions"],
                "requires_prod_keys": bool(g.get("requires_prod_keys")),
                "has_reference_hash": bool(g.get("expected_sha256")),
                "notes": g.get("notes", ""),
                "native_notes": (g.get("native_port") or {}).get("notes", ""),
                "emulator_notes": (g.get("emulator_fallback") or {}).get("notes", ""),
                "busy": self._ingest.busy(g["id"]) or self._procs.build_running(g["id"]),
                "checklist": sysfiles.game_checklist(g, self._manifest.games, self._state),
                **st,
                **self._region_info(g, st),
            })
        return {
            "ok": True,
            "version": __version__,
            "games": games,
            "eras": ERA_GROUPS,
            "settings": self._state.settings,
            "running": self._procs.running(),
            "base_dir": str(paths.base_dir()),
            "first_run": self._first_run,
            "new_games": self._new_games,
            "series": SERIES,
        }

    def _port_index(self, game_id: str) -> Optional[int]:
        """The native port this game uses (or would get from Install): the player's pick,
        else the one Install everything chooses, else the first listed."""
        lst = catalog.ports(game_id)
        if not lst:
            return None
        idx = self._state.native_override(game_id).get("port_index")
        if isinstance(idx, int) and 0 <= idx < len(lst):
            return idx
        best = catalog.best_port(game_id, allow_unvetted=True)
        return best if best is not None else 0

    def _region_info(self, game: dict[str, Any], st: dict[str, Any]) -> dict[str, Any]:
        """Which dump region the native port needs, what the linked file looks like, and
        whether they fit (None = can't tell)."""
        idx = self._port_index(game["id"])
        port = catalog.ports(game["id"])[idx] if idx is not None else None
        wanted = (port or {}).get("regions")
        rec = st.get("file") or {}
        name = Path(rec.get("original") or rec.get("path") or "").name
        have = scan.detect_regions(name) if name else []
        return {"native_port_name": (port or {}).get("name", ""), "native_regions": wanted,
                "file_regions": have, "region_ok": scan.region_fits(have, wanted)}

    def reload_manifest(self) -> dict[str, Any]:
        self._load_manifest()
        return self.get_library()

    def get_settings(self) -> dict[str, Any]:
        return self._ok(settings=self._state.settings)

    def set_settings(self, changes: dict[str, Any]) -> dict[str, Any]:
        return self._ok(settings=self._state.update_settings(changes or {}))

    # ------------------------------------------------------------- per game
    def set_mode(self, game_id: str, mode: Optional[str]) -> dict[str, Any]:
        if mode not in ("native", "emulator", None, "auto"):
            return self._err("mode must be native, emulator or auto")
        self._game(game_id)
        self._state.update_game(game_id, mode=None if mode == "auto" else mode)
        return self._ok(status=launcher.compute_status(self._game(game_id), self._state))

    def set_bypass(self, game_id: str, enabled: bool) -> dict[str, Any]:
        self._game(game_id)
        self._state.update_game(game_id, bypass_hash_check=bool(enabled) or None)
        return self._ok()

    def unlink(self, game_id: str) -> dict[str, Any]:
        game = self._game(game_id)
        rec = self._state.game(game_id).get("file")
        if rec and rec.get("link_mode") in ("copy", "hardlink", "extracted"):
            p = Path(rec["path"])
            try:
                if paths.game_dir(game_id) in p.resolve().parents and p.exists():
                    p.unlink()
            except OSError:
                pass
        self._state.update_game(game_id, file=None)
        return self._ok(status=launcher.compute_status(game, self._state))

    # ------------------------------------------------------------- linking
    def _file_types(self, game: dict[str, Any]) -> tuple[str, ...]:
        exts = list(game["accepted_extensions"]) + [".zip"]
        pattern = ";".join(f"*{e}" for e in dict.fromkeys(exts))
        return (f"{game['platform']} dumps ({pattern})", "All files (*.*)")

    def _open_dialog(self, file_types: tuple[str, ...], directory: str = "") -> Optional[str]:
        if not self._window:
            return None
        import webview  # local import: tests run without a GUI
        dialog = getattr(getattr(webview, "FileDialog", None), "OPEN", None)
        if dialog is None:
            dialog = getattr(webview, "OPEN_DIALOG", 10)
        if directory and not Path(directory).is_dir():
            directory = ""
        result = self._window.create_file_dialog(dialog, directory=directory, allow_multiple=False,
                                                 file_types=file_types)
        if not result:
            return None
        return result[0] if isinstance(result, (list, tuple)) else str(result)

    def pick_game_file(self, game_id: str) -> dict[str, Any]:
        game = self._game(game_id)
        path = self._open_dialog(self._file_types(game))
        if not path:
            return self._err("cancelled")
        return self.ingest_path(game_id, path)

    def ingest_path(self, game_id: str, path: str) -> dict[str, Any]:
        game = self._game(game_id)
        if not self._ingest.start(game, path, on_done=lambda r: self._after_ingest(game)):
            return self._err("Already processing a file for this game.")
        return self._ok(started=True)

    def cancel_ingest(self, game_id: str) -> dict[str, Any]:
        return self._ok(cancelled=self._ingest.cancel(game_id))

    def _after_ingest(self, game: dict[str, Any]) -> None:
        st = launcher.compute_status(game, self._state)
        if st["status"] == "needs_keys":
            self._emit({"type": "need_keys", "game_id": game["id"]})
        elif st["status"] == "needs_setup":
            self._emit({"type": "build_log", "game_id": game["id"],
                        "line": "Native port needs a one-time setup/recompile step - starting it now."})
            self.run_setup(game["id"])
        self._emit({"type": "library_changed"})

    def pick_keys_file(self, game_id: str) -> dict[str, Any]:
        game = self._game(game_id)
        path = self._open_dialog(("Switch key file (*.keys)", "All files (*.*)"))
        if not path:
            return self._err("cancelled")
        return self.link_keys(game_id, path)

    def link_keys(self, game_id: str, path: str) -> dict[str, Any]:
        game = self._game(game_id)
        try:
            ingest_keys(game, path, self._state)
        except IngestError as exc:
            return self._err(str(exc))
        self._after_ingest(game)
        return self._ok()

    def set_drop_target(self, game_id: Optional[str]) -> dict[str, Any]:
        with self._lock:
            self._drop_target = game_id or None
        return self._ok()

    def _handle_native_drop(self, event: dict[str, Any]) -> None:
        """Called by pywebview's DOM drop handler with full file paths."""
        try:
            files = event.get("dataTransfer", {}).get("files", [])
        except AttributeError:
            files = []
        with self._lock:
            target = self._drop_target
        if not files:
            return
        if not target:
            # dropped on the library, not on a card: treat it as "Find my games"
            fulls = [f.get("pywebviewFullPath") for f in files if isinstance(f, dict) and f.get("pywebviewFullPath")]
            if fulls:
                self._emit({"type": "scan_result", **self.scan_paths(fulls)})
            return
        full = files[0].get("pywebviewFullPath") if isinstance(files[0], dict) else None
        if not full:
            self._emit({"type": "ingest_error", "game_id": target,
                        "message": "Couldn't read the dropped file's path. Use 'Link Game File' instead."})
            return
        game = self._game(target)
        if full.lower().endswith(".keys"):
            res = self.link_keys(target, full)
            if not res["ok"]:
                self._emit({"type": "ingest_error", "game_id": target, "message": res["error"]})
            return
        self._emit({"type": "ingest_status", "game_id": target, "message": f"Received {Path(full).name}"})
        self.ingest_path(game["id"], full)

    # ------------------------------------------------------- emulators & ports
    # Everything the player picks here is stored in user_files/_coinblock/state.json.
    # The manifest is never written.
    def _games(self) -> list[dict[str, Any]]:
        return self._manifest.games if self._manifest else []

    def _runner_known(self, runner_type: str) -> bool:
        return runner_type in runners.runner_types(self._games())

    def _core_known(self, core_name: str) -> bool:
        for g in self._games():
            cp = (g.get("emulator_fallback") or {}).get("core_path") or ""
            if cp and Path(cp.replace("\\", "/")).name == core_name:
                return True
        return False

    def _hide_unreviewed(self) -> bool:
        return bool(self._state.settings.get("hide_unreviewed_ports"))

    def _visible_ports(self, lst: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Port lists for the UI: unreviewed ones dropped when Settings hides them, and each
        port says whether the player already confirmed "I understand" for it."""
        acked = set(self._state.settings.get("acknowledged_ports") or [])
        hide = self._hide_unreviewed()
        return [dict(p, acknowledged=p["repo"] in acked) for p in lst if p.get("vetted") or not hide]

    def _setup(self) -> dict[str, Any]:
        ov = runners.setup_overview(self._games(), self._state)
        for n in ov.get("natives", []):
            n["ports"] = self._visible_ports(n.get("ports") or [])
        for r in ov["runners"]:
            rt = r["runner_type"]
            r["checklist"] = sysfiles.runner_checklist(rt, self._games(), self._state)
            r["controller"] = {"auto": autoconfig.is_auto(rt), "steps": autoconfig.GUIDED.get(rt, []),
                               "layout": autoconfig.DOLPHIN_LAYOUT if rt == "dolphin" else ""}
        return ov

    def _changed(self, **extra: Any) -> dict[str, Any]:
        self._emit({"type": "library_changed"})
        return self._ok(setup=self._setup(), **extra)

    def get_setup(self) -> dict[str, Any]:
        """Runners (with cores), native port summary and first-run flags for the Setup screen."""
        if not self._manifest:
            return self._err(self._manifest_error or "manifest not loaded")
        return self._ok(setup=self._setup(), first_run=self._first_run)

    def set_runner_path(self, runner_type: str, path: str) -> dict[str, Any]:
        if not self._runner_known(runner_type):
            return self._err(f"Unknown emulator type '{runner_type}'.")
        try:
            p = runners.validate_pick(path, "exe")
        except runners.PickError as exc:
            return self._err(str(exc))
        self._state.update_runner(runner_type, executable_path=runners.storable(p))
        return self._changed(path=str(p))

    def pick_runner(self, runner_type: str) -> dict[str, Any]:
        if not self._runner_known(runner_type):
            return self._err(f"Unknown emulator type '{runner_type}'.")
        # pywebview only accepts "Words (*.ext;*.ext)" filters, so no exe names here;
        # the UI shows which file to pick and validate_pick checks the extension.
        path = self._open_dialog(("Programs (*.exe)", "All files (*.*)"), str(paths.base_dir() / "emulators"))
        if not path:
            return self._err("cancelled")
        return self.set_runner_path(runner_type, path)

    def clear_runner(self, runner_type: str) -> dict[str, Any]:
        """Forget the picked exe (launch args override is kept)."""
        self._state.update_runner(runner_type, executable_path=None)
        return self._changed()

    def set_runner_args(self, runner_type: str, args: Optional[str]) -> dict[str, Any]:
        """args: one line of arguments, or None/"" to reset to the manifest template."""
        if not self._runner_known(runner_type):
            return self._err(f"Unknown emulator type '{runner_type}'.")
        if args is None or str(args).strip() == "":
            self._state.update_runner(runner_type, args_template=None)
            return self._changed()
        try:
            tpl = runners.parse_args(args)
        except runners.PickError as exc:
            return self._err(str(exc))
        self._state.update_runner(runner_type, args_template=tpl)
        return self._changed()

    def set_core_path(self, core_name: str, path: str) -> dict[str, Any]:
        if not self._core_known(core_name):
            return self._err(f"Unknown core '{core_name}'.")
        try:
            p = runners.validate_pick(path, "core")
        except runners.PickError as exc:
            return self._err(str(exc))
        self._state.set_core(core_name, runners.storable(p))
        return self._changed(path=str(p))

    def pick_core(self, core_name: str) -> dict[str, Any]:
        if not self._core_known(core_name):
            return self._err(f"Unknown core '{core_name}'.")
        start = paths.base_dir() / "emulators"
        ra = runners.effective_emulator(
            next(g for g in self._games() if (g.get("emulator_fallback") or {}).get("runner_type") == "retroarch"),
            self._state) if self._runner_known("retroarch") else {}
        if ra.get("executable_path") and runners.is_found(ra.get("_exe_source", "")):
            start = Path(ra["executable_path"]).parent / "cores"
        path = self._open_dialog(("Libretro cores (*.dll)", "All files (*.*)"), str(start))
        if not path:
            return self._err("cancelled")
        return self.set_core_path(core_name, path)

    def clear_core(self, core_name: str) -> dict[str, Any]:
        self._state.set_core(core_name, None)
        return self._changed()

    def auto_detect(self) -> dict[str, Any]:
        """Scan emulators/ and native_ports/ (and a few usual install folders)."""
        if not self._manifest:
            return self._err(self._manifest_error or "manifest not loaded")
        try:
            found = runners.auto_detect(self._games(), self._state)
        except OSError as exc:
            return self._err(f"Auto-detect failed: {exc}")
        return self._changed(found=found)

    def pick_tools_folder(self) -> dict[str, Any]:
        """'Already have tools?': pick the folder holding your emulators / PC ports; CoinBlock Launcher finds them."""
        path = self._open_folder_dialog()
        if not path:
            return self._err("cancelled")
        return self.scan_tools_folder(path)

    def scan_tools_folder(self, path: str) -> dict[str, Any]:
        if not self._manifest:
            return self._err(self._manifest_error or "manifest not loaded")
        root = Path(str(path).strip().strip('"'))
        if not root.is_dir():
            return self._err(f"Folder not found:\n  {root}")
        try:
            found = runners.auto_detect(self._games(), self._state, extra_roots=[root])
        except OSError as exc:
            return self._err(f"Couldn't read that folder: {exc}")
        return self._changed(found=found, folder=str(root))

    # ---- one-click installs + official links ----
    def _on_install_event(self, event: dict[str, Any]) -> None:
        if event.get("type") == "install_done" and self._manifest:
            key = event.get("key", "")
            if event.get("ok") and key.startswith("runner:") and event.get("path"):
                rt = key.split(":", 1)[1]
                if autoconfig.is_auto(rt):
                    try:
                        res = autoconfig.configure(rt, Path(event["path"]), owned=True)
                        if res.get("message"):
                            event["message"] = (event.get("message", "") + " " + res["message"]).strip()
                    except OSError:
                        pass
            event["setup"] = self._setup()
            if event.get("key", "").startswith("native:"):
                gid = event["key"].split(":", 1)[1]
                if event.get("ok") and event.get("build") and (self._state.game(gid) or {}).get("file"):
                    threading.Timer(0.2, lambda: self.run_setup(gid)).start()
                try:
                    event["native"] = runners.native_config(self._game(gid), self._state)
                except Exception:
                    pass
            self._emit({"type": "library_changed"})
        self._emit(event)

    def _needed(self, scope: Any, community: bool = True) -> dict[str, Any]:
        """What's missing to play, native first.

        For each game ('linked' = games with a dump linked, 'all' = every game):
          1. a native port is already there      -> nothing
          2. a one-click port exists              -> that port (plus the emulator only when the
                                                     port needs extracted files CoinBlock Launcher can't make)
          3. otherwise                            -> the emulator (and its core)
        community=False skips newer community ports and uses the emulator for those games.
        """
        games = self._games()
        if isinstance(scope, (list, tuple)):  # quick start: the games just found, before linking finishes
            want = set(scope)
            games = [g for g in games if g["id"] in want]
        elif scope == "linked":
            games = [g for g in games if (self._state.game(g["id"]) or {}).get("file")]
        prefer_native = self._state.settings.get("prefer_native", True)
        community = bool(community) and not self._hide_unreviewed()
        busy = set(self._installs.busy())
        rts, cores, ports, unvetted, wrong_region = [], [], [], 0, []
        for g in games:
            gid = g["id"]
            emu = g.get("emulator_fallback") or {}
            st = launcher.compute_status(g, self._state)
            nat = st.get("native") or {}
            override = (self._state.game(gid) or {}).get("mode")
            native_wanted = prefer_native and override != "emulator"
            if native_wanted and (nat.get("executable_found") or nat.get("build_tool_found")):
                continue
            if native_wanted:
                idx = catalog.best_port(gid, allow_unvetted=community)
                if idx is not None:
                    rec = (self._state.game(gid) or {}).get("file") or {}
                    fname = Path(rec.get("original") or rec.get("path") or "").name
                    wanted = catalog.ports(gid)[idx].get("regions")
                    if fname and scan.region_fits(scan.detect_regions(fname), wanted) is False:
                        # the PC version can't read this dump: don't install it, use the emulator
                        wrong_region.append({"game_id": gid, "title": g["title"], "needs": wanted,
                                             "port": catalog.ports(gid)[idx]["name"]})
                        idx = None
                if idx is not None:
                    p = catalog.ports(gid)[idx]
                    if f"native:{gid}" not in busy:
                        ports.append({"game_id": gid, "index": idx, "name": p["name"], "title": g["title"],
                                      "vetted": p["vetted"]})
                        unvetted += 0 if p["vetted"] else 1
                    if not p["needs_extracted"]:
                        continue
            rt = emu.get("runner_type")
            if not rt:
                continue
            eff = runners.effective_emulator(g, self._state)
            if not runners.is_found(eff.get("_exe_source", "none")):
                if rt not in rts and catalog.emulator(rt):
                    rts.append(rt)
            elif eff.get("_core_name") and eff.get("_core_source") not in ("user", "manifest", "runner_folder"):
                if eff["_core_name"] not in cores and eff["_core_name"] in catalog.CORES:
                    cores.append(eff["_core_name"])
        vc = installer.vcredist_missing() and any(r in catalog.NEEDS_VCREDIST for r in rts)
        files = sysfiles.missing_required(self._games(), self._state)
        port_label = ([f"native ports for {len(ports)} games" if len(ports) > 1 else f"the {ports[0]['name']} native port"]
                      if ports else [])
        return {"ports": ports, "unvetted": unvetted, "runners": rts, "cores": cores, "vcredist": vc, "files": files,
                "wrong_region": wrong_region,
                "labels": port_label + [catalog.EMULATORS[r]["name"] for r in rts] + cores
                + (["Visual C++ runtime"] if vc else [])}

    def get_needed(self, scope: Any = "linked") -> dict[str, Any]:
        if not self._manifest:
            return self._err(self._manifest_error or "manifest not loaded")
        return self._ok(needed=self._needed(scope))

    def install_needed(self, scope: Any = "linked", community: bool = False) -> dict[str, Any]:
        """One press: native ports first, then any emulator / core still missing (and the VC++ runtime)."""
        if not self._manifest:
            return self._err(self._manifest_error or "manifest not loaded")
        need = self._needed(scope, community=bool(community))
        keys, errors = [], []
        # choosing "I understand, install them too" (or ticking it in Quick start) is the
        # one-time confirmation for each unreviewed port in this batch
        for p in need["ports"]:
            if not p["vetted"]:
                self._ack(catalog.ports(p["game_id"])[p["index"]]["repo"])
        for p in need["ports"]:
            try:
                keys.append(self._installs.install_port(p["game_id"], p["index"]))
            except installer.InstallError as exc:
                errors.append(f"{p['title']}: {exc}")
        for rt in need["runners"]:
            try:
                keys.append(self._installs.install_runner(rt))
            except installer.InstallError as exc:
                errors.append(f"{rt}: {exc}")
        for c in need["cores"]:
            r = self.install_core(c)
            keys.append(r["key"]) if r.get("ok") else errors.append(r.get("error", c))
        if need["vcredist"] and not need["runners"]:
            try:
                keys.append(self._installs.install_vcredist())
            except installer.InstallError as exc:
                errors.append(str(exc))
        return self._ok(keys=keys, errors=errors, needed=need)

    # ---- system files checklist (BIOS / keys / firmware) + controller setup ----
    def get_checklist(self, runner_type: str) -> dict[str, Any]:
        if not self._runner_known(runner_type):
            return self._err(f"Unknown emulator: {runner_type}")
        return self._ok(checklist=sysfiles.runner_checklist(runner_type, self._games(), self._state))

    def pick_system_file(self, runner_type: str, item_id: str) -> dict[str, Any]:
        item = next((i for i in sysfiles.ITEMS.get(runner_type, []) if i["id"] == item_id), None)
        if item is None:
            return self._err("Unknown item.")
        name = item.get("file_name", "file")
        path = self._open_dialog((f"{name} (*{Path(name).suffix})", "All files (*.*)"))
        if not path:
            return self._err("cancelled")
        return self.add_system_file(runner_type, item_id, path)

    def add_system_file(self, runner_type: str, item_id: str, path: str) -> dict[str, Any]:
        try:
            res = sysfiles.add_file(runner_type, item_id, path, self._games(), self._state)
        except (sysfiles.FileCheckError, OSError) as exc:
            return self._err(str(exc))
        return self._changed(added=res)

    def setup_controller(self, runner_type: str) -> dict[str, Any]:
        """Write the controller/fullscreen setup (backs up what it replaces)."""
        g = next((g for g in self._games() if (g.get("emulator_fallback") or {}).get("runner_type") == runner_type), None)
        if g is None:
            return self._err(f"Unknown emulator: {runner_type}")
        eff = runners.effective_emulator(g, self._state)
        exe = paths.resolve_user_path(eff.get("executable_path"))
        if not exe or not runners.is_found(eff.get("_exe_source", "none")):
            return self._err("Install or pick the emulator first.")
        owned = paths.base_dir() / "emulators" in exe.resolve().parents
        try:
            res = autoconfig.configure(runner_type, exe, owned=owned, overwrite=True)
        except OSError as exc:
            return self._err(f"Couldn't write the controller setup: {exc}")
        return self._ok(result=res)

    def open_runner(self, runner_type: str) -> dict[str, Any]:
        """Open the emulator on its own (e.g. to install firmware from its menu)."""
        if self._procs.running():
            return self._err("A game is running.")
        g = next((g for g in self._games() if (g.get("emulator_fallback") or {}).get("runner_type") == runner_type), None)
        if g is None:
            return self._err(f"Unknown emulator: {runner_type}")
        eff = runners.effective_emulator(g, self._state)
        exe = paths.resolve_user_path(eff.get("executable_path"))
        if not exe or not exe.is_file():
            return self._err("Install or pick the emulator first.")
        import subprocess
        try:
            subprocess.Popen([str(exe)], cwd=str(exe.parent), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as exc:
            return self._err(f"Couldn't open it: {exc}")
        return self._ok()

    def install_vcredist(self) -> dict[str, Any]:
        try:
            return self._ok(key=self._installs.install_vcredist())
        except installer.InstallError as exc:
            return self._err(str(exc))

    # ---- "Find my games": scan a folder for the player's own dumps ----
    def _open_folder_dialog(self) -> Optional[str]:
        if not self._window:
            return None
        import webview
        dialog = getattr(getattr(webview, "FileDialog", None), "FOLDER", None)
        if dialog is None:
            dialog = getattr(webview, "FOLDER_DIALOG", 20)
        result = self._window.create_file_dialog(dialog)
        if not result:
            return None
        return result[0] if isinstance(result, (list, tuple)) else str(result)

    def pick_scan_folder(self) -> dict[str, Any]:
        path = self._open_folder_dialog()
        if not path:
            return self._err("cancelled")
        return self.scan_folder(path)

    def scan_folder(self, path: str) -> dict[str, Any]:
        if not self._manifest:
            return self._err(self._manifest_error or "manifest not loaded")
        root = Path(str(path).strip().strip('"'))
        if not root.is_dir():
            return self._err(f"Folder not found:\n  {root}")
        res = scan.scan(root, self._games())
        for m in res["matches"]:
            m["already_linked"] = bool((self._state.game(m["game_id"]) or {}).get("file"))
            self._annotate_region(m)
        res["needs_keys"] = [g["id"] for g in self._games() if g.get("requires_prod_keys")
                             and any(m["game_id"] == g["id"] for m in res["matches"])]
        return self._ok(folder=str(root), **res)

    def _annotate_region(self, m: dict[str, Any]) -> None:
        """Add the PC version's region needs to a Find-my-games match, so the list can say
        "this dump won't work with the PC version, it'll use the emulator" before linking."""
        idx = self._port_index(m["game_id"])
        port = catalog.ports(m["game_id"])[idx] if idx is not None else None
        wanted = (port or {}).get("regions")
        m.setdefault("regions", scan.detect_regions(m.get("name", "")))
        m["native_port_name"] = (port or {}).get("name", "")
        m["native_regions"] = wanted
        m["region_ok"] = scan.region_fits(m["regions"], wanted)

    def scan_paths(self, items: list) -> dict[str, Any]:
        """Dropped folders and/or files -> the same review list as scan_folder."""
        games = self._games()
        merged: dict[str, Any] = {"matches": [], "keys": [], "files_seen": 0, "truncated": False}
        folders = []
        for it in items:
            p = Path(str(it))
            if p.is_dir():
                folders.append(str(p))
                r = scan.scan(p, games)
                merged["files_seen"] += r["files_seen"]
                merged["truncated"] |= r["truncated"]
                merged["keys"] += r["keys"]
                merged["matches"] += r["matches"]
            elif p.is_file():
                merged["files_seen"] += 1
                if p.name.lower() == "prod.keys":
                    merged["keys"].append(str(p))
                    continue
                gid = scan.match_zip_name(p, games) if p.suffix.lower() == ".zip" else scan.match_file(p, games)
                if gid:
                    g = self._game(gid)
                    merged["matches"].append({"game_id": gid, "title": g["title"], "path": str(p), "name": p.name,
                                              "size": p.stat().st_size, "others": 0})
        best: dict[str, Any] = {}
        for m in merged["matches"]:
            if m["game_id"] not in best or m["size"] > best[m["game_id"]]["size"]:
                best[m["game_id"]] = m
        order = [g["id"] for g in games]
        merged["matches"] = sorted(best.values(), key=lambda m: order.index(m["game_id"]))
        for m in merged["matches"]:
            m["already_linked"] = bool((self._state.game(m["game_id"]) or {}).get("file"))
            self._annotate_region(m)
        merged["needs_keys"] = [m["game_id"] for m in merged["matches"] if self._game(m["game_id"]).get("requires_prod_keys")]
        merged["folder"] = folders[0] if len(folders) == 1 and len(items) == 1 else f"{len(items)} dropped item(s)"
        merged["ok"] = True
        return merged

    def link_many(self, items: list, keys_path: Optional[str] = None) -> dict[str, Any]:
        """Link several dumps one after another in the background (items: [{game_id, path}])."""
        jobs = []
        for it in items or []:
            try:
                jobs.append((self._game(it["game_id"]), str(it["path"])))
            except Exception:
                continue
        if not jobs:
            return self._err("Nothing to link.")

        def run() -> None:
            if keys_path:
                for g in self._games():
                    if g.get("requires_prod_keys") and any(j[0]["id"] == g["id"] for j in jobs):
                        try:
                            ingest_keys(g, keys_path, self._state)
                        except IngestError as exc:
                            self._emit({"type": "batch_note", "ok": False,
                                        "message": f"prod.keys not linked: {exc}"})
                            break
            for n, (g, p) in enumerate(jobs, 1):
                done = threading.Event()
                self._emit({"type": "batch_progress", "index": n, "total": len(jobs), "title": g["title"]})
                if self._ingest.start(g, p, on_done=lambda r, g=g: (self._after_ingest(g), done.set())):
                    while not done.wait(0.5):
                        if not self._ingest.busy(g["id"]):
                            break
            self._emit({"type": "batch_done", "total": len(jobs)})
            self._emit({"type": "library_changed"})

        threading.Thread(target=run, name="link-many", daemon=True).start()
        return self._ok(started=len(jobs))

    def install_runner(self, runner_type: str) -> dict[str, Any]:
        """Download the emulator's official Windows build into emulators/ and set it."""
        if not self._runner_known(runner_type):
            return self._err(f"Unknown emulator type '{runner_type}'.")
        try:
            return self._ok(key=self._installs.install_runner(runner_type))
        except installer.InstallError as exc:
            return self._err(str(exc))

    def install_core(self, core_name: str) -> dict[str, Any]:
        if not self._core_known(core_name):
            return self._err(f"Unknown core '{core_name}'.")
        ra_exe = None
        if self._runner_known("retroarch"):
            g = next(g for g in self._games() if (g.get("emulator_fallback") or {}).get("runner_type") == "retroarch")
            eff = runners.effective_emulator(g, self._state)
            if runners.is_found(eff.get("_exe_source", "")):
                ra_exe = eff["executable_path"]
        try:
            return self._ok(key=self._installs.install_core(core_name, ra_exe))
        except installer.InstallError as exc:
            return self._err(str(exc))

    def _ack(self, repo: str) -> None:
        acked = list(self._state.settings.get("acknowledged_ports") or [])
        if repo not in acked:
            self._state.update_settings({"acknowledged_ports": acked + [repo]})

    def port_gate(self, game_id: str, index: int = 0) -> dict[str, Any]:
        """Whether installing this port needs the one-time "Community build, not reviewed" confirmation."""
        self._game(game_id)
        lst = catalog.ports(game_id)
        i = int(index)
        if not (0 <= i < len(lst)):
            return self._err("Unknown port.")
        p = lst[i]
        acked = p["repo"] in (self._state.settings.get("acknowledged_ports") or [])
        return self._ok(vetted=bool(p["vetted"]), acknowledged=acked, hidden=not p["vetted"] and self._hide_unreviewed(),
                        needs_ack=not p["vetted"] and not acked, name=p["name"], repo=p["repo"])

    def ack_port(self, game_id: str, index: int = 0) -> dict[str, Any]:
        """The player pressed "I understand" for an unreviewed port: remembered, asked once per port."""
        g = self.port_gate(game_id, index)
        if not g["ok"]:
            return g
        self._ack(g["repo"])
        log.info("unreviewed port acknowledged: %s", g["repo"])
        return self._ok(acknowledged=True)

    def install_port(self, game_id: str, index: int = 0) -> dict[str, Any]:
        """Download a native port's Windows release into native_ports/<game_id>/ and set its exe.

        Unreviewed community ports (vetted: false) need ack_port first, and can't be
        installed at all while Settings > Hide unreviewed community ports is on."""
        g = self.port_gate(game_id, index)
        if not g["ok"]:
            return g
        if g["hidden"]:
            return self._err("Unreviewed community ports are hidden in Settings. Turn that off to install this one.")
        if g["needs_ack"]:
            return {"ok": False, "needs_ack": True,
                    "error": f"{g['name']} is a community build CoinBlock Launcher hasn't reviewed. Confirm first."}
        try:
            return self._ok(key=self._installs.install_port(game_id, int(index)))
        except installer.InstallError as exc:
            return self._err(str(exc))

    def port_trust(self, game_id: str, index: int = 0) -> dict[str, Any]:
        """Public facts about a port's GitHub repo (age, stars, last change), shown before an unreviewed install."""
        self._game(game_id)
        lst = catalog.ports(game_id)
        i = int(index)
        if not (0 <= i < len(lst)):
            return self._err("Unknown port.")
        p = lst[i]
        pinned = (p["install"] or {}).get("tag", "")
        try:
            info = installer.repo_info(p["repo"])
        except Exception:  # offline / rate limited: still let the player decide, just without the numbers
            return self._ok(trust={"repo": p["repo"], "pinned_tag": pinned, "unknown": True,
                                   "warning": "CoinBlock Launcher couldn't reach GitHub to check this project."})
        return self._ok(trust=info | {"pinned_tag": pinned, "warning": installer.trust_warning(info)})

    def installs_running(self) -> dict[str, Any]:
        return self._ok(keys=self._installs.busy())

    def open_url(self, url: str) -> dict[str, Any]:
        """Open an official project page from the catalog in the default browser."""
        if url not in catalog.known_urls():
            return self._err("That link isn't one of CoinBlock Launcher's known pages.")
        import webbrowser
        webbrowser.open(url)
        return self._ok()

    def complete_setup(self, done: bool = True) -> dict[str, Any]:
        """Mark the first-run wizard finished/skipped (False shows it again)."""
        self._state.update_settings({"setup_complete": bool(done)})
        self._first_run = False
        return self._ok(settings=self._state.settings)

    # ---- per-game native port / static recomp ----
    def get_native_config(self, game_id: str) -> dict[str, Any]:
        n = runners.native_config(self._game(game_id), self._state)
        n["ports"] = self._visible_ports(n.get("ports") or [])
        return self._ok(native=n)

    _NATIVE_FIELDS = {"executable_path": "exe", "build_tool_path": "tool"}
    _NATIVE_ARGS = {"launch_args": "launch_args_template", "build_args": "build_args_template"}

    def set_native_config(self, game_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        """changes may hold executable_path, build_tool_path, launch_args, build_args.

        Paths: None or "" resets to the manifest path. Args: one line of text
        ("" means no arguments); None resets to the manifest template."""
        game = self._game(game_id)
        updates: dict[str, Any] = {}
        try:
            for key, val in (changes or {}).items():
                if key in self._NATIVE_FIELDS:
                    if val is None or str(val).strip() == "":
                        updates[key] = None
                    else:
                        updates[key] = runners.storable(runners.validate_pick(val, self._NATIVE_FIELDS[key]))
                elif key in self._NATIVE_ARGS:
                    tpl_key = self._NATIVE_ARGS[key]
                    if val is None:
                        idx = self._state.native_override(game_id).get("port_index")
                        lst = catalog.ports(game_id)
                        if tpl_key == "launch_args_template" and idx is not None and 0 <= idx < len(lst):
                            updates[tpl_key] = list(lst[idx].get("launch_args") or [])
                        elif tpl_key == "build_args_template" and idx is not None and 0 <= idx < len(lst) \
                                and lst[idx].get("build_args"):
                            updates[tpl_key] = list(lst[idx]["build_args"])
                        else:
                            updates[tpl_key] = None
                    else:
                        tpl = runners.parse_args(val)
                        default = (game.get("native_port") or {}).get(tpl_key) or []
                        updates[tpl_key] = None if tpl == launcher.split_template(default) else tpl
                else:
                    return self._err(f"Unknown setting '{key}'.")
        except runners.PickError as exc:
            return self._err(str(exc))
        self._state.update_native(game_id, **updates)
        self._emit({"type": "library_changed"})
        return self._ok(native=runners.native_config(game, self._state),
                        status=launcher.compute_status(game, self._state))

    def pick_native_file(self, game_id: str, field: str) -> dict[str, Any]:
        """field: 'executable_path' or 'build_tool_path'. Opens a picker and saves the choice."""
        game = self._game(game_id)
        if field not in self._NATIVE_FIELDS:
            return self._err("field must be executable_path or build_tool_path")
        folder = paths.base_dir() / "native_ports" / game_id
        if not folder.is_dir():
            folder = paths.base_dir() / "native_ports"
        if field == "executable_path":
            types = ("Programs (*.exe)", "All files (*.*)")
        else:
            types = ("Setup tools (*.exe;*.bat;*.cmd)", "All files (*.*)")
        path = self._open_dialog(types, str(folder))
        if not path:
            return self._err("cancelled")
        return self.set_native_config(game_id, {field: path})

    # ------------------------------------------------------------- running
    def play(self, game_id: str) -> dict[str, Any]:
        game = self._game(game_id)
        try:
            if installer.switch_to_built(self._state, game_id) is not None:
                self._emit({"type": "library_changed"})
            cmd = launcher.build_launch_command(game, self._state)
            launcher.install_keys(game, self._state, cmd["section"])
            hint = None
            if cmd["mode"] == "native":
                placed = launcher.place_rom_for_port(game, self._state, cmd["section"])
                port = launcher.port_for(game, self._state)
                if port and port.get("rom_pick"):
                    rom = str(placed or (self._state.game(game_id).get("file") or {}).get("path", ""))
                    hint = {"port": port["name"], "path": rom, "placed": placed is not None,
                            "copied": launcher.copy_to_clipboard(rom), "first_run": port.get("first_run", "")}
            cmd["env"] = controllers.launch_env(self._state.controllers())
            self._procs.launch(game, cmd)
        except launcher.LaunchError as exc:
            return self._err(str(exc))
        except OSError as exc:
            return self._err(f"Could not prepare launch: {exc}")
        return self._ok(mode=cmd["mode"], argv=cmd["argv"], rom_hint=hint)

    def stop_game(self) -> dict[str, Any]:
        return self._ok(stopped=self._procs.stop_game())

    def run_setup(self, game_id: str) -> dict[str, Any]:
        game = self._game(game_id)
        try:
            cmd = launcher.build_setup_command(game, self._state)
            self._procs.run_setup(game, cmd, on_done=lambda code: self._emit({"type": "library_changed"}))
        except launcher.LaunchError as exc:
            self._emit({"type": "build_log", "game_id": game_id, "line": f"ERROR: {exc}"})
            return self._err(str(exc))
        return self._ok(started=True)

    def cancel_setup(self, game_id: str) -> dict[str, Any]:
        return self._ok(cancelled=self._procs.cancel_setup(game_id))

    # ------------------------------------------------------------- controllers
    # Non-standard pads (off-brand N64 and the like): map once, and every game
    # CoinBlock Launcher starts gets the mapping through SDL_GAMECONTROLLERCONFIG.
    def _on_pad_mapped(self, guid: str, name: str, bindings: dict[str, Any]) -> None:
        self._state.set_controller(guid, {"name": name, "bindings": bindings})

    def _pads_payload(self) -> dict[str, Any]:
        live = self._pads.poll()
        saved = self._state.controllers()
        for d in live["devices"]:
            d["mapped"] = controllers.is_saved(saved, d["guid"])
        connected = {v for d in live["devices"] for v in controllers.guid_variants(d["guid"])}
        live["saved"] = [{"guid": g, "name": r.get("name", ""), "buttons": len(r.get("bindings") or {})}
                         for g, r in saved.items() if g not in connected]
        return self._ok(**live)

    def controllers_open(self) -> dict[str, Any]:
        if not controllers.available():
            return self._err("Controller mapping needs pygame, which this build doesn't include.")
        self._pads.open()
        return self._pads_payload()

    def controllers_poll(self) -> dict[str, Any]:
        return self._pads_payload()

    def controllers_map(self, instance_id: int) -> dict[str, Any]:
        self._pads.begin(instance_id)
        return self._ok()

    def controllers_skip(self) -> dict[str, Any]:
        self._pads.skip()
        return self._ok()

    def controllers_cancel(self) -> dict[str, Any]:
        self._pads.cancel()
        return self._ok()

    def controllers_forget(self, guid: str) -> dict[str, Any]:
        saved = self._state.controllers()
        for v in controllers.guid_variants(guid):
            if v in saved:
                self._state.set_controller(v, None)
        return self._pads_payload()

    def controllers_close(self) -> dict[str, Any]:
        self._pads.close()
        return self._ok()

    # ------------------------------------------------------------- updates
    def get_app_info(self) -> dict[str, Any]:
        """Version, install mode, the crash note and the result of an update that just finished."""
        note = self._session.get("note") or {}
        return self._ok(version=__version__, mode=paths.install_mode(),
                        crashed=bool(self._session.get("crashed")), crash_kind=note.get("kind", ""),
                        after_update=self._after_update,
                        check_updates=bool(self._state.settings.get("check_updates", True)),
                        logs_folder=str(applog.log_dir()))

    def check_update(self, manual: bool = False) -> dict[str, Any]:
        """Ask GitHub for the newest release (on start, unless Settings turned it off; or Check now).
        Offline or rate limited: a quiet answer, never an error dialog."""
        if not manual and not self._state.settings.get("check_updates", True):
            return self._ok(update={"status": "off", "current": __version__})
        info = updater.check_latest(__version__)
        log.info("update check: %s (latest %s)", info.get("status"), info.get("latest", "?"))
        mode = paths.install_mode()
        want = updater.SETUP_NAME if mode == "installed" else updater.ZIP_NAME
        can = (info.get("status") == "newer" and mode in ("portable", "installed")
               and want in (info.get("assets") or {}) and updater.SUMS_NAME in (info.get("assets") or {}))
        self._update_info = info if info.get("status") == "newer" else None
        slim = {k: v for k, v in info.items() if k != "assets"}
        return self._ok(update=slim | {"can_self_update": bool(can), "mode": mode})

    def start_update(self) -> dict[str, Any]:
        """Download and verify the new version in the background (update_progress / update_ready /
        update_failed events). The app keeps working; nothing is replaced until it restarts."""
        info = self._update_info
        if not info:
            return self._err("No newer version to install. Press Check now first.")
        if self._update_plan:
            return self._ok(ready=True)
        if self._update_busy:
            return self._ok(busy=True)
        self._update_busy = True
        mode = paths.install_mode()

        def run() -> None:
            try:
                plan = updater.stage(info, mode, lambda pct, msg: self._emit(
                    {"type": "update_progress", "percent": pct, "message": msg}))
                self._update_plan = plan
                log.info("update %s downloaded and verified", plan.get("version"))
                self._emit({"type": "update_ready", "version": plan.get("version")})
            except Exception as exc:
                log.warning("update failed: %s", exc)
                self._emit({"type": "update_failed", "message": str(exc)})
            finally:
                self._update_busy = False

        threading.Thread(target=run, daemon=True, name="update").start()
        return self._ok(started=True)

    def restart_to_update(self) -> dict[str, Any]:
        """Close CoinBlock Launcher; the update helper replaces the app files and opens it again."""
        if not self._update_plan:
            return self._err("The update isn't downloaded yet.")
        self._restart_requested = True
        w = self._window
        if w is not None:
            threading.Timer(0.3, lambda: w.destroy()).start()
        return self._ok()

    def finish_update_on_exit(self) -> Optional[list[str]]:
        """Called by main.py after the window closed: hand a downloaded update to the helper.
        Without Restart now, it's still applied, just without opening the app again."""
        if not self._update_plan:
            return None
        try:
            cmd = updater.launch_helper(self._update_plan, paths.exe_dir(), os.getpid(), self._restart_requested)
            log.info("update helper started")
            return cmd
        except Exception as exc:
            log.error("couldn't start the update helper: %s", exc)
            return None

    def open_release_page(self) -> dict[str, Any]:
        url = (self._update_info or {}).get("url") or updater.RELEASES_PAGE
        try:
            updater.check_host(url)
        except updater.UpdateError as exc:
            return self._err(str(exc))
        import webbrowser
        webbrowser.open(url)
        return self._ok()

    # ------------------------------------------------------------- diagnostics
    def log_js_error(self, info: Any = None) -> dict[str, Any]:
        applog.log_js_error(info)
        return self._ok()

    def _diag_info(self) -> dict[str, Any]:
        pads = [r.get("name") or g for g, r in self._state.controllers().items()]
        try:
            for d in self._pads.poll().get("devices", []):
                if d.get("name") and d["name"] not in pads:
                    pads.append(d["name"])
        except Exception:
            pass
        found: list[str] = []
        try:
            ov = self._setup()
            found = [r.get("name") or r["runner_type"] for r in ov.get("runners", []) if r.get("found")]
            found += [f"{n['title']} (PC port)" for n in ov.get("natives", []) if n.get("found")]
        except Exception:
            pass
        note = self._session.get("note") or {}
        return {"mode": paths.install_mode(), "pads": pads, "runners": found,
                "data_folder": str(paths.base_dir()),
                "crash": note.get("kind") if self._session.get("crashed") else ""}

    def get_diagnostics(self) -> dict[str, Any]:
        return self._ok(text=applog.diagnostics(self._diag_info()))

    def copy_diagnostics(self) -> dict[str, Any]:
        """Settings > Copy diagnostics: version, Windows, pads, emulators found and the last 200
        log lines, with the user's folder shown as %USERPROFILE%."""
        text = applog.diagnostics(self._diag_info())
        return self._ok(text=text, copied=launcher.copy_to_clipboard(text))

    def open_logs_folder(self) -> dict[str, Any]:
        d = applog.log_dir()
        d.mkdir(parents=True, exist_ok=True)
        return self._open(d)

    def dismiss_crash_note(self) -> dict[str, Any]:
        applog.clear_crash_note()
        self._session["crashed"] = False
        return self._ok()

    # ------------------------------------------------------------- folders
    def open_mods_folder(self, game_id: str) -> dict[str, Any]:
        return self._open(launcher.mods_folder(self._game(game_id)))

    def open_saves_folder(self, game_id: str) -> dict[str, Any]:
        return self._open(launcher.saves_folder(self._game(game_id)))

    def open_game_folder(self, game_id: str) -> dict[str, Any]:
        self._game(game_id)
        return self._open(paths.game_dir(game_id))

    def open_data_folder(self, name: str) -> dict[str, Any]:
        if name not in paths.USER_DATA_DIRS:
            return self._err("unknown folder")
        return self._open(paths.base_dir() / name)

    def reveal_game_file(self, game_id: str) -> dict[str, Any]:
        """Show the linked dump in Explorer, so it's easy to pick in a port's own first-run picker."""
        f = (self._state.game(game_id).get("file") or {}).get("path")
        if not f or not Path(f).exists():
            return self._err("Link your game file first.")
        try:
            import os
            import subprocess
            if os.name == "nt":
                subprocess.Popen(["explorer", "/select,", str(Path(f))])
            else:
                launcher.open_folder(Path(f).parent)
        except Exception as exc:
            return self._err(str(exc))
        return self._ok(path=f)

    def _open(self, p: Path) -> dict[str, Any]:
        try:
            launcher.open_folder(p)
        except Exception as exc:
            return self._err(str(exc))
        return self._ok(path=str(p))

    # ------------------------------------------------------------- covers
    def get_cover(self, game_id: str) -> Optional[str]:
        """Cover art as a data URI: the player's own user_files/<id>/cover.png first, then a
        downloaded one (Settings > Download covers), else None (the UI draws a placeholder)."""
        self._game(game_id)
        gdir = paths.game_dir(game_id)
        cands = [gdir / name for name in COVER_NAMES]
        if self._state.settings.get("download_covers", True):
            cached = covers.cached_path(game_id)
            if cached:
                cands.append(cached)
        for p in cands:
            if p.is_file() and 0 < p.stat().st_size < 8 * 1024 * 1024:
                name = p.name.lower()
                mime = "image/png" if name.endswith("png") else (
                    "image/webp" if name.endswith("webp") else "image/jpeg")
                return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()
        return None

    def fetch_covers(self, force: bool = False) -> dict[str, Any]:
        """Download missing box art in the background (cover_ready / covers_done events).
        force=True tries every game again, including ones with no thumbnail last time."""
        if not self._manifest:
            return self._err(self._manifest_error or "manifest not loaded")
        if not force and not self._state.settings.get("download_covers", True):
            return self._ok(started=0, busy=False)
        n = self._covers.start(self._games(), force=bool(force))
        return self._ok(started=n, busy=self._covers.busy())
