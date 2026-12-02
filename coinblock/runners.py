"""Emulators, libretro cores and native ports picked by the player in the UI.

The manifest describes *what* each game needs (runner type, default relative
paths, argument templates). The player tells CoinBlock Launcher *where* their programs
are from the Setup screen; those choices live in state.json (see state.py) and
are merged here, never written back into the manifest.

Resolution order for every executable / core:
    1. the path the player picked (absolute, or relative to the CoinBlock Launcher folder)
    2. the manifest's path (relative to the CoinBlock Launcher folder)
    3. not configured
A picked path that has gone missing falls back to the manifest path when that
exists; otherwise the missing picked path is reported so the UI can say so.
"""
from __future__ import annotations

import json
import re
import os
from pathlib import Path
from typing import Any, Iterable, Optional

from . import catalog, paths

# --------------------------------------------------------------------------
# Catalog of known runner types (anything else in a manifest still works,
# with a generic label and the manifest's exe name as the hint).
# --------------------------------------------------------------------------
RUNNER_CATALOG: dict[str, dict[str, Any]] = {
    "retroarch": {
        "label": "RetroArch",
        "exe_names": ["retroarch.exe"],
        "hint": "Pick retroarch.exe in your RetroArch folder. Cores in its cores\\ folder are found automatically.",
        "common": [
            r"C:\RetroArch-Win64\retroarch.exe",
            r"C:\RetroArch\retroarch.exe",
            r"%ProgramFiles%\RetroArch\retroarch.exe",
            r"%ProgramFiles%\RetroArch-Win64\retroarch.exe",
            r"%APPDATA%\RetroArch\retroarch.exe",
            r"%ProgramFiles(x86)%\Steam\steamapps\common\RetroArch\retroarch.exe",
        ],
    },
    "dolphin": {
        "label": "Dolphin",
        "exe_names": ["Dolphin.exe"],
        "hint": "Pick Dolphin.exe.",
        "common": [r"%ProgramFiles%\Dolphin-x64\Dolphin.exe", r"%ProgramFiles%\Dolphin\Dolphin.exe"],
    },
    "cemu": {
        "label": "Cemu",
        "exe_names": ["Cemu.exe"],
        "hint": "Pick Cemu.exe.",
        "common": [r"%ProgramFiles%\Cemu\Cemu.exe", r"%LOCALAPPDATA%\Programs\Cemu\Cemu.exe"],
    },
    "melonds": {
        "label": "melonDS",
        "exe_names": ["melonDS.exe"],
        "hint": "Pick melonDS.exe.",
        "common": [r"%ProgramFiles%\melonDS\melonDS.exe"],
    },
    "azahar": {
        "label": "Azahar (3DS, Citra family)",
        "exe_names": ["azahar.exe", "azahar-qt.exe", "citra-qt.exe", "citra.exe"],
        "hint": "Pick azahar.exe (older Citra-family builds: citra-qt.exe).",
        "common": [r"%ProgramFiles%\Azahar\azahar.exe", r"%LOCALAPPDATA%\Programs\Azahar\azahar.exe"],
    },
    "ryujinx": {
        "label": "Switch emulator (Ryujinx family)",
        "exe_names": ["Ryujinx.exe", "Ryujinx.Ava.exe"],
        "hint": "Pick Ryujinx.exe. Another Switch emulator works too: pick its exe and adjust its launch arguments under Advanced.",
        "common": [r"%ProgramFiles%\Ryujinx\Ryujinx.exe", r"%LOCALAPPDATA%\Programs\Ryujinx\Ryujinx.exe"],
        # where non-portable Ryujinx installs read prod.keys from
        "keys_fallback": r"%APPDATA%\Ryujinx\system",
    },
}
RUNNER_ORDER = list(RUNNER_CATALOG)

CORE_LABELS = {
    "mesen_libretro.dll": "Mesen core",
    "snes9x_libretro.dll": "Snes9x core",
    "gambatte_libretro.dll": "Gambatte core",
    "mupen64plus_next_libretro.dll": "Mupen64Plus-Next core",
}

EXE_EXTS = (".exe",)
CORE_EXTS = (".dll",)
TOOL_EXTS = (".exe", ".bat", ".cmd")
KIND_EXTS = {"exe": EXE_EXTS, "core": CORE_EXTS, "tool": TOOL_EXTS}
KIND_WORDS = {"exe": "a program (.exe)", "core": "a libretro core (.dll)", "tool": "a program or script (.exe, .bat, .cmd)"}

# executables that are never the game/emulator itself (skipped by auto-detect)
_IGNORE_EXE_PREFIXES = ("unins", "vc_redist", "vcredist", "dxsetup", "crashpad", "crash_handler",
                        "updater", "update", "maintenancetool", "notification_helper")
_IGNORE_EXE_PARTS = ("unins", "updater", "redist", "crashpad", "crash_handler", "dxsetup", "maintenancetool")


def is_helper_exe(name: str) -> bool:
    """Uninstallers, updaters, crash reporters... never the game or emulator itself."""
    n = name.lower()
    return n.startswith(_IGNORE_EXE_PREFIXES) or any(part in n for part in _IGNORE_EXE_PARTS)


class PickError(ValueError):
    """A picked file is unusable; the message is shown to the player."""


# --------------------------------------------------------------------------
# Validation + storage format of picked paths
# --------------------------------------------------------------------------
def validate_pick(value: Any, kind: str) -> Path:
    """Check a picked path: it must exist, be a file, and have the right extension."""
    if kind not in KIND_EXTS:
        raise PickError(f"unknown file kind '{kind}'")
    if not value or not str(value).strip():
        raise PickError("No file chosen.")
    p = paths.resolve_user_path(str(value).strip().strip('"'))
    assert p is not None
    if not p.exists():
        raise PickError(f"File not found:\n  {p}")
    if not p.is_file():
        raise PickError(f"That is a folder, not a file:\n  {p}")
    if p.suffix.lower() not in KIND_EXTS[kind]:
        raise PickError(f"{p.name} is not {KIND_WORDS[kind]}.")
    return p


def storable(p: Path) -> str:
    """Store picks inside the CoinBlock Launcher folder relative to it (so a portable
    folder can move drives); anything else is stored as an absolute path."""
    try:
        rel = p.resolve().relative_to(paths.base_dir().resolve())
        return rel.as_posix()
    except ValueError:
        return str(p.resolve())


def _pick_existing(user_value: Optional[str], manifest_value: Optional[str]) -> tuple[Optional[Path], str]:
    """Apply the resolution order. Returns (path, source) where source is one of
    user | manifest | user_missing | manifest_missing | none."""
    up = paths.resolve_user_path(user_value) if user_value else None
    mp = paths.resolve_user_path(manifest_value) if manifest_value else None
    if up is not None and up.is_file():
        return up, "user"
    if mp is not None and mp.is_file():
        return mp, "manifest"
    if up is not None:
        return up, "user_missing"
    if mp is not None:
        return mp, "manifest_missing"
    return None, "none"


def is_found(source: str) -> bool:
    return source in ("user", "manifest")


# --------------------------------------------------------------------------
# Argument templates edited as one line of text in the UI
# --------------------------------------------------------------------------
def format_args(template: Any) -> str:
    """List template -> one editable line. Elements with spaces are double-quoted."""
    if template is None:
        return ""
    if isinstance(template, str):
        return template
    out = []
    for part in template:
        s = str(part)
        out.append(f'"{s}"' if (s == "" or any(c.isspace() for c in s)) else s)
    return " ".join(out)


def parse_args(text: Any) -> list[str]:
    """One editable line -> list template.

    Splits on whitespace; double quotes group words. Backslashes are kept as
    they are (Windows paths), unlike POSIX shell splitting. A JSON array
    (starting with '[') is accepted too.
    """
    if text is None:
        return []
    if isinstance(text, list):
        return [str(t) for t in text]
    s = str(text).strip()
    if not s:
        return []
    if s.startswith("["):
        try:
            val = json.loads(s)
        except json.JSONDecodeError as exc:
            raise PickError(f"Arguments look like JSON but aren't valid: {exc}") from exc
        if not isinstance(val, list) or not all(isinstance(v, (str, int, float)) for v in val):
            raise PickError("A JSON argument list must be an array of strings.")
        return [str(v) for v in val]
    out: list[str] = []
    cur: list[str] = []
    in_quote = had_token = False
    for ch in s:
        if ch == '"':
            in_quote = not in_quote
            had_token = True
        elif ch.isspace() and not in_quote:
            if had_token:
                out.append("".join(cur))
                cur, had_token = [], False
        else:
            cur.append(ch)
            had_token = True
    if in_quote:
        raise PickError("Arguments have an unclosed double quote.")
    if had_token:
        out.append("".join(cur))
    return out


# --------------------------------------------------------------------------
# Effective (merged) sections used for status + launching
# --------------------------------------------------------------------------
def _rebase_keys_dir(runner_type: str, manifest_section: dict[str, Any], user_exe: Path) -> Optional[str]:
    """When the player picked their own emulator exe, follow it with keys_install_dir.

    e.g. manifest exe emulators/Ryujinx/Ryujinx.exe + keys dir emulators/Ryujinx/portable/system
    -> <picked exe folder>/portable/system when that portable folder exists, otherwise
    the runner's non-portable location (Ryujinx: %APPDATA%\\Ryujinx\\system).
    """
    keys = manifest_section.get("keys_install_dir")
    if not keys:
        return keys
    fallback = RUNNER_CATALOG.get(runner_type, {}).get("keys_fallback")
    m_exe = manifest_section.get("executable_path") or ""
    if not os.path.isabs(os.path.expandvars(keys)) and m_exe:
        m_dir = Path(m_exe.replace("\\", "/")).parent
        k = Path(keys.replace("\\", "/"))
        try:
            rel = k.relative_to(m_dir)
        except ValueError:
            return keys
        if rel.parts and ((user_exe.parent / rel.parts[0]).exists() or not fallback):
            return str(user_exe.parent / rel)
        if fallback:
            return fallback
    return keys


def effective_emulator(game: dict[str, Any], state: Any) -> dict[str, Any]:
    """The game's emulator_fallback merged with what the player picked."""
    base = game.get("emulator_fallback") or {}
    if not base:
        return {}
    sec = dict(base)
    rt = base.get("runner_type", "")
    picked = state.runner(rt) if (state is not None and rt) else {}
    exe, src = _pick_existing(picked.get("executable_path"), base.get("executable_path"))
    sec["executable_path"] = str(exe) if exe else ""
    sec["_exe_source"] = src
    if isinstance(picked.get("args_template"), list):
        sec["args_template"] = picked["args_template"]
        sec["_args_overridden"] = True
    if src == "user" and exe is not None:
        sec["keys_install_dir"] = _rebase_keys_dir(rt, base, exe)
    core_m = base.get("core_path")
    if core_m:
        name = Path(core_m.replace("\\", "/")).name
        user_core = (state.core(name).get("path") if state is not None else None)
        candidates: list[tuple[Optional[str], str]] = [(user_core, "user")]
        if src == "user" and exe is not None:
            candidates.append((str(exe.parent / "cores" / name), "runner_folder"))
        candidates.append((core_m, "manifest"))
        chosen, csrc = None, "none"
        for val, label in candidates:
            p = paths.resolve_user_path(val) if val else None
            if p is not None and p.is_file():
                chosen, csrc = p, label
                break
        if chosen is None:
            if user_core:
                chosen, csrc = paths.resolve_user_path(user_core), "user_missing"
            else:
                chosen, csrc = paths.resolve_user_path(core_m), "manifest_missing"
        sec["core_path"] = str(chosen) if chosen else ""
        sec["_core_name"] = name
        sec["_core_source"] = csrc
    return sec


def effective_native(game: dict[str, Any], state: Any) -> dict[str, Any]:
    """The game's native_port merged with the player's per-game overrides."""
    base = game.get("native_port") or {}
    if not base:
        return {}
    sec = dict(base)
    o = state.native_override(game["id"]) if state is not None else {}
    exe, src = _pick_existing(o.get("executable_path"), base.get("executable_path"))
    sec["executable_path"] = str(exe) if exe else ""
    sec["_exe_source"] = src
    tool, tsrc = _pick_existing(o.get("build_tool_path"), base.get("build_tool_path"))
    sec["build_tool_path"] = str(tool) if tool else ""
    sec["_tool_source"] = tsrc
    for key in ("launch_args_template", "build_args_template"):
        if isinstance(o.get(key), list):
            sec[key] = o[key]
            sec[f"_{key}_overridden"] = True
    return sec


# --------------------------------------------------------------------------
# Setup screen model
# --------------------------------------------------------------------------
def runner_types(games: Iterable[dict[str, Any]]) -> list[str]:
    seen: list[str] = []
    for g in games:
        rt = (g.get("emulator_fallback") or {}).get("runner_type")
        if rt and rt not in seen:
            seen.append(rt)
    return sorted(seen, key=lambda r: (RUNNER_ORDER.index(r) if r in RUNNER_ORDER else 99, r))


def runner_meta(rt: str, sample: dict[str, Any]) -> dict[str, Any]:
    cat = RUNNER_CATALOG.get(rt)
    if cat:
        return cat
    exe_name = Path((sample.get("executable_path") or f"{rt}.exe").replace("\\", "/")).name
    return {"label": rt.title(), "exe_names": [exe_name], "hint": f"Pick {exe_name}.", "common": []}


def _unique(seq: Iterable[str]) -> list[str]:
    out: list[str] = []
    for s in seq:
        if s not in out:
            out.append(s)
    return out


def setup_overview(games: list[dict[str, Any]], state: Any) -> dict[str, Any]:
    runners = []
    any_found = False
    for rt in runner_types(games):
        rgames = [g for g in games if (g.get("emulator_fallback") or {}).get("runner_type") == rt]
        sample = rgames[0]["emulator_fallback"]
        meta = runner_meta(rt, sample)
        eff = effective_emulator(rgames[0], state)
        picked = state.runner(rt)
        found = is_found(eff["_exe_source"])
        any_found = any_found or found
        cores = []
        core_names = _unique(Path(g["emulator_fallback"]["core_path"].replace("\\", "/")).name
                             for g in rgames if g["emulator_fallback"].get("core_path"))
        for name in core_names:
            cgames = [g for g in rgames if g["emulator_fallback"].get("core_path", "").replace("\\", "/").endswith("/" + name)
                      or g["emulator_fallback"].get("core_path") == name]
            ceff = effective_emulator(cgames[0], state)
            cores.append({
                "name": name,
                "label": CORE_LABELS.get(name, name.replace("_libretro.dll", "").replace("_", " ").title() + " core"),
                "systems": _unique(g["platform"] for g in cgames),
                "game_count": len(cgames),
                "path": ceff.get("core_path", ""),
                "source": ceff.get("_core_source", "none"),
                "found": ceff.get("_core_source") in ("user", "manifest", "runner_folder"),
                "user_path": state.core(name).get("path", ""),
                "hint": f"Pick {name} (in RetroArch's cores folder).",
                "installable": name in catalog.CORES,
                "docs": catalog.CORES.get(name, {}).get("docs", ""),
            })
        runners.append({
            "runner_type": rt,
            "label": meta["label"],
            "hint": meta["hint"],
            "exe_names": meta["exe_names"],
            "systems": _unique(g["platform"] for g in rgames),
            "game_count": len(rgames),
            "path": eff.get("executable_path", ""),
            "source": eff["_exe_source"],
            "found": found,
            "user_path": picked.get("executable_path", ""),
            "manifest_path": sample.get("executable_path", ""),
            "args": format_args(eff.get("args_template")),
            "default_args": format_args(sample.get("args_template")),
            "args_overridden": bool(eff.get("_args_overridden")),
            "cores": cores,
            "ready": found and all(c["found"] for c in cores),
            "info": catalog.public_emulator(rt),
        })
    natives = []
    for g in games:
        if not g.get("native_port"):
            continue
        n = effective_native(g, state)
        nf = is_found(n["_exe_source"]) or is_found(n["_tool_source"])
        any_found = any_found or nf
        natives.append({"id": g["id"], "title": g["title"], "status": g["native_port"].get("status", "placeholder"),
                        "found": nf, "source": n["_exe_source"], "path": n.get("executable_path", ""),
                        "ports": catalog.public_ports(g["id"])})
    any_picked = bool(state.data.get("runners") or state.data.get("cores")
                      or any((v or {}).get("native") for v in state.data.get("games", {}).values()))
    return {
        "runners": runners,
        "natives": natives,
        "any_configured": any_found or any_picked,
        "setup_complete": bool(state.settings.get("setup_complete")),
        "emulators_dir": str(paths.base_dir() / "emulators"),
        "native_ports_dir": str(paths.base_dir() / "native_ports"),
    }


def native_config(game: dict[str, Any], state: Any) -> dict[str, Any]:
    """What the drawer's 'Native port / recomp' section shows."""
    base = game.get("native_port") or {}
    eff = effective_native(game, state)
    o = state.native_override(game["id"])
    return {
        "game_id": game["id"],
        "status": base.get("status", "none"),
        "project_hint": base.get("project_hint", ""),
        "executable_path": eff.get("executable_path", ""),
        "executable_source": eff.get("_exe_source", "none"),
        "executable_found": is_found(eff.get("_exe_source", "none")),
        "user_executable_path": o.get("executable_path", ""),
        "manifest_executable_path": base.get("executable_path", ""),
        "build_tool_path": eff.get("build_tool_path", ""),
        "build_tool_source": eff.get("_tool_source", "none"),
        "build_tool_found": is_found(eff.get("_tool_source", "none")),
        "user_build_tool_path": o.get("build_tool_path", ""),
        "manifest_build_tool_path": base.get("build_tool_path", ""),
        "launch_args": format_args(eff.get("launch_args_template")),
        "build_args": format_args(eff.get("build_args_template")),
        "default_launch_args": format_args(base.get("launch_args_template")),
        "default_build_args": format_args(base.get("build_args_template")),
        "launch_args_overridden": bool(eff.get("_launch_args_template_overridden")),
        "build_args_overridden": bool(eff.get("_build_args_template_overridden")),
        "ports": catalog.public_ports(game["id"]),
        "port_index": state.native_override(game["id"]).get("port_index") if state is not None else None,
    }


# --------------------------------------------------------------------------
# Auto-detect
# --------------------------------------------------------------------------
def _walk_files(root: Path, max_depth: int, max_dirs: int = 4000) -> Iterable[Path]:
    if not root.is_dir():
        return
    root_depth = len(root.parts)
    visited = 0
    for dirpath, dirnames, filenames in os.walk(root):
        visited += 1
        if visited > max_dirs:
            return
        depth = len(Path(dirpath).parts) - root_depth
        if depth >= max_depth:
            dirnames[:] = []
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d.lower() not in ("mods", "saves", "shaders", "cache")]
        for f in filenames:
            yield Path(dirpath) / f


def _expand_common(value: str) -> Optional[Path]:
    expanded = os.path.expandvars(value)
    if "%" in expanded or "$" in expanded:
        return None  # variable not defined on this machine
    return Path(expanded)


def auto_detect(games: list[dict[str, Any]], state: Any, search_common: bool = True,
                extra_roots: Optional[list[Path]] = None) -> list[dict[str, Any]]:
    """Fill in runners, cores and native ports that aren't found yet.

    Looks in emulators/ and native_ports/ next to CoinBlock Launcher (a few folders deep)
    and, if search_common, a short list of usual install folders. Only ever
    sets things that are currently not found; never overrides a working pick.
    """
    found: list[dict[str, Any]] = []
    base = paths.base_dir()
    emu_files = list(_walk_files(base / "emulators", max_depth=4))
    extra_files: list[Path] = []
    for root in extra_roots or []:
        extra_files += list(_walk_files(root, max_depth=5, max_dirs=8000))
    emu_files += extra_files
    by_name: dict[str, list[Path]] = {}
    for f in emu_files:
        by_name.setdefault(f.name.lower(), []).append(f)

    for rt in runner_types(games):
        rgames = [g for g in games if (g.get("emulator_fallback") or {}).get("runner_type") == rt]
        eff = effective_emulator(rgames[0], state)
        if is_found(eff["_exe_source"]):
            continue
        meta = runner_meta(rt, rgames[0]["emulator_fallback"])
        hit: Optional[Path] = None
        for name in meta["exe_names"]:
            cands = sorted(by_name.get(name.lower(), []), key=lambda p: len(p.parts))
            if cands:
                hit = cands[0]
                break
        if hit is None and search_common:
            for c in meta.get("common", []):
                p = _expand_common(c)
                if p is not None and p.is_file():
                    hit = p
                    break
        if hit is not None:
            state.update_runner(rt, executable_path=storable(hit))
            found.append({"kind": "runner", "id": rt, "label": meta["label"], "path": str(hit)})

    # libretro cores not found next to the (possibly just detected) runner
    for g in games:
        emu = g.get("emulator_fallback") or {}
        if not emu.get("core_path"):
            continue
        eff = effective_emulator(g, state)
        if eff.get("_core_source") in ("user", "manifest", "runner_folder"):
            continue
        name = eff["_core_name"]
        cands = sorted(by_name.get(name.lower(), []), key=lambda p: len(p.parts))
        if cands:
            state.set_core(name, storable(cands[0]))
            found.append({"kind": "core", "id": name, "label": CORE_LABELS.get(name, name), "path": str(cands[0])})

    # native ports: exactly one plausible .exe in native_ports/<game_id>/
    for g in games:
        if not g.get("native_port"):
            continue
        eff = effective_native(g, state)
        if is_found(eff["_exe_source"]):
            continue
        folder = base / "native_ports" / g["id"]
        exes = [p for p in _walk_files(folder, max_depth=2)
                if p.suffix.lower() == ".exe" and not is_helper_exe(p.name)]
        hit = None
        # a program a port's README names, in native_ports/<id>/ or a folder the player picked
        for idx, pat in catalog.PORT_EXES.get(g["id"], []):
            cands = sorted((p for p in exes + extra_files if re.search(pat, p.name, re.I)), key=lambda p: len(p.parts))
            if cands:
                hit = (idx, cands[0])
                break
        if hit is None and len(exes) == 1:
            hit = (None, exes[0])
        if hit is not None:
            changes: dict[str, Any] = {"executable_path": storable(hit[1])}
            if hit[0] is not None:
                port = catalog.ports(g["id"])[hit[0]]
                changes.update(port_index=hit[0], launch_args_template=list(port.get("launch_args") or []))
            state.update_native(g["id"], **changes)
            found.append({"kind": "native", "id": g["id"], "label": g["title"], "path": str(hit[1])})
    return found
