"""System files checklist: BIOS, keys and firmware each emulator needs.

CoinBlock Launcher never downloads or ships any of these. The checklist only tells the
player what is missing for the games they linked, checks the files they pick
(size / format), and copies them to the place the emulator reads them from.

Need levels:
    required     - the emulator can't run the game without it
    conditional  - required only for some dump formats (`for_exts`)
    recommended  - most games run without it, some need it
    optional     - the emulator has a built-in replacement
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Any, Iterable, Optional

from . import paths, runners

ITEMS: dict[str, list[dict[str, Any]]] = {
    "retroarch": [{
        "id": "disksys",
        "label": "Famicom Disk System BIOS (disksys.rom)",
        "need": "conditional",
        "for_exts": [".fds"],
        "file_name": "disksys.rom",
        "sizes": [8192],
        "where": "system",
        "why": "Only for .fds dumps (the Japanese Lost Levels). .nes dumps don't need it.",
        "how": "Dump it from your own Famicom Disk System, then press Add file.",
    }],
    "cemu": [{
        "id": "keys_txt",
        "label": "Wii U keys (keys.txt)",
        "need": "conditional",
        "for_exts": [".wud", ".wux"],
        "file_name": "keys.txt",
        "where": "cemu_data",
        "why": "Only for encrypted .wud/.wux dumps. .wua and .rpx dumps don't need it.",
        "how": "Make keys.txt from your own Wii U, then press Add file.",
    }],
    "ryujinx": [{
        "id": "prod_keys",
        "label": "Switch keys (prod.keys)",
        "need": "required",
        "file_name": "prod.keys",
        "where": "keys_dir",
        "why": "Every Switch game needs it.",
        "how": "Dump prod.keys from your own Switch, then press Add file. CoinBlock Launcher copies it to every Switch game.",
    }, {
        "id": "firmware",
        "label": "Switch firmware",
        "need": "recommended",
        "where": "firmware_dir",
        "manual": True,
        "why": "Many games start without it; some need it.",
        "how": "Press Open emulator, then Actions (or Tools) > Install Firmware and pick the firmware you dumped from your own Switch.",
    }],
    "melonds": [{
        "id": "ds_bios",
        "label": "DS BIOS & firmware",
        "need": "optional",
        "manual": True,
        "why": "melonDS has built-in replacements, so both DS games run without them.",
        "how": "If you have dumps from your own DS, set them in melonDS: Config > Emu settings > DS-mode.",
    }],
    "dolphin": [],
    "azahar": [],
}

NOTHING_NEEDED = {
    "dolphin": "Nothing extra needed. Dolphin runs GameCube and Wii discs on its own.",
    "azahar": "Nothing extra needed for decrypted dumps.",
}

REQUIRED_LEVELS = ("required", "conditional")


class FileCheckError(ValueError):
    pass


def _exe_dir(rt: str, games: list[dict[str, Any]], state: Any) -> tuple[Optional[Path], dict[str, Any]]:
    for g in games:
        if (g.get("emulator_fallback") or {}).get("runner_type") == rt:
            eff = runners.effective_emulator(g, state)
            exe = paths.resolve_user_path(eff.get("executable_path"))
            if exe and runners.is_found(eff.get("_exe_source", "none")):
                return exe.parent, eff
            return None, eff
    return None, {}


def _cemu_dirs(exe_dir: Path) -> list[Path]:
    out = []
    if (exe_dir / "portable").is_dir():
        out.append(exe_dir / "portable")
    out.append(exe_dir)
    appdata = os.environ.get("APPDATA")
    if appdata:
        out.append(Path(appdata) / "Cemu")
    return out


def locations(rt: str, item: dict[str, Any], exe_dir: Optional[Path], eff: dict[str, Any]) -> tuple[list[Path], Optional[Path]]:
    """(paths that count as present, path a picked file is copied to)."""
    if exe_dir is None:
        return [], None
    w = item.get("where")
    name = item.get("file_name", "")
    if w == "system":
        p = exe_dir / "system" / name
        return [p], p
    if w == "cemu_data":
        cands = [d / name for d in _cemu_dirs(exe_dir)]
        target = cands[0]
        if not (exe_dir / "portable").is_dir() and len(cands) > 2 and cands[2].parent.is_dir():
            target = cands[2]   # installed (non-portable) Cemu reads %APPDATA%\Cemu
        return cands, target
    if w in ("keys_dir", "firmware_dir"):
        kd = paths.resolve_user_path(eff.get("keys_install_dir")) if eff.get("keys_install_dir") else None
        if kd is None:
            return [], None
        if w == "keys_dir":
            return [kd / name], kd / name
        return [kd.parent / "bis" / "system" / "Contents" / "registered"], None
    return [], None


def _present(item: dict[str, Any], cands: Iterable[Path]) -> Optional[Path]:
    for p in cands:
        try:
            if item.get("where") == "firmware_dir":
                if p.is_dir() and any(p.iterdir()):
                    return p
            elif p.is_file() and p.stat().st_size > 0:
                return p
        except OSError:
            continue
    return None


def _linked_exts(games: list[dict[str, Any]], state: Any) -> set[str]:
    out = set()
    for g in games:
        f = (state.game(g["id"]) or {}).get("file") or {}
        src = f.get("path") or f.get("original") or ""
        if src:
            out.add(Path(src).suffix.lower())
    return out


def _needed_now(item: dict[str, Any], rgames: list[dict[str, Any]], state: Any) -> bool:
    """Is this item required for the games the player linked?"""
    linked = [g for g in rgames if (state.game(g["id"]) or {}).get("file")]
    if item["need"] == "required":
        return bool(linked)
    if item["need"] == "conditional":
        return bool(_linked_exts(linked, state) & set(item.get("for_exts", [])))
    return False


def _keys_linked(rgames: list[dict[str, Any]], state: Any) -> bool:
    for g in rgames:
        k = ((state.game(g["id"]) or {}).get("keys") or {}).get("path")
        if k and Path(k).is_file():
            return True
    return False


def runner_checklist(rt: str, games: list[dict[str, Any]], state: Any) -> dict[str, Any]:
    rgames = [g for g in games if (g.get("emulator_fallback") or {}).get("runner_type") == rt]
    exe_dir, eff = _exe_dir(rt, games, state)
    items = []
    for it in ITEMS.get(rt, []):
        cands, target = locations(rt, it, exe_dir, eff)
        hit = _present(it, cands)
        if it["id"] == "prod_keys" and hit is None and _keys_linked(rgames, state):
            hit = Path("linked")  # copied into place at launch
        items.append({
            "id": it["id"], "label": it["label"], "need": it["need"],
            "why": it["why"], "how": it["how"],
            "present": hit is not None,
            "path": str(hit) if hit is not None and str(hit) != "linked" else "",
            "needed_now": _needed_now(it, rgames, state),
            "can_add": not it.get("manual") and (target is not None or it["id"] == "prod_keys"),
            "manual": bool(it.get("manual")),
            "runner_found": exe_dir is not None,
            "for_exts": it.get("for_exts", []),
        })
    return {"runner_type": rt, "items": items, "nothing": NOTHING_NEEDED.get(rt, "") if not items else ""}


def missing_required(games: list[dict[str, Any]], state: Any) -> list[dict[str, Any]]:
    out = []
    for rt in runners.runner_types(games):
        for it in runner_checklist(rt, games, state)["items"]:
            if it["needed_now"] and not it["present"]:
                out.append({"runner_type": rt, "id": it["id"], "label": it["label"]})
    return out


def game_checklist(game: dict[str, Any], games: list[dict[str, Any]], state: Any) -> list[dict[str, Any]]:
    """The checklist items that matter for one game (its own linked file decides conditionals)."""
    rt = (game.get("emulator_fallback") or {}).get("runner_type")
    if not rt:
        return []
    out = []
    exts = _linked_exts([game], state)
    for it in runner_checklist(rt, games, state)["items"]:
        if it["need"] == "conditional":
            if exts and not (exts & set(it["for_exts"])):
                continue
            if not exts and not (set(game.get("accepted_extensions", [])) & set(it["for_exts"])):
                continue
        it = dict(it, needed_now=it["need"] == "required" or bool(exts & set(it["for_exts"])))
        out.append(it)
    return out


# --------------------------------------------------------------------------
# Adding a file the player picked
# --------------------------------------------------------------------------
_HEX32 = re.compile(r"\b[0-9a-fA-F]{32}\b")


def check_file(rt: str, item: dict[str, Any], src: Path) -> None:
    if not src.is_file():
        raise FileCheckError(f"File not found: {src}")
    size = src.stat().st_size
    if item.get("sizes") and size not in item["sizes"]:
        raise FileCheckError(f"That isn't {item['file_name']}: expected {item['sizes'][0]:,} bytes, got {size:,}.")
    if item["id"] == "keys_txt":
        if size == 0 or size > 1024 * 1024:
            raise FileCheckError("That doesn't look like keys.txt (unexpected size).")
        if not _HEX32.search(src.read_text(encoding="utf-8", errors="replace")):
            raise FileCheckError("That doesn't look like keys.txt (no 32-character keys inside).")


def add_file(rt: str, item_id: str, src_path: str, games: list[dict[str, Any]], state: Any) -> dict[str, Any]:
    item = next((i for i in ITEMS.get(rt, []) if i["id"] == item_id), None)
    if item is None or item.get("manual"):
        raise FileCheckError("That item can't be added as a file.")
    src = Path(src_path)
    if item_id == "prod_keys":
        from .ingest import IngestError, ingest_keys
        linked = 0
        for g in games:
            if g.get("requires_prod_keys") and (g.get("emulator_fallback") or {}).get("runner_type") == rt:
                try:
                    ingest_keys(g, src, state)
                    linked += 1
                except IngestError as exc:
                    raise FileCheckError(str(exc)) from exc
        exe_dir, eff = _exe_dir(rt, games, state)
        _, target = locations(rt, item, exe_dir, eff)
        if target is not None:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
        return {"copied_to": str(target) if target else "", "games": linked}
    exe_dir, eff = _exe_dir(rt, games, state)
    if exe_dir is None:
        raise FileCheckError("Install or pick the emulator first, so CoinBlock Launcher knows where to put the file.")
    check_file(rt, item, src)
    _, target = locations(rt, item, exe_dir, eff)
    if target is None:
        raise FileCheckError("CoinBlock Launcher doesn't know where this emulator keeps that file.")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, target)
    return {"copied_to": str(target), "games": 0}
