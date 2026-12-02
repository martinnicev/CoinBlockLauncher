"""'Find my games': scan a folder the player picks and match their own dumps to cards.

Matching uses the file name (No-Intro / Redump style names and disc IDs) plus
the extension each game accepts. A file is only proposed when exactly one game
wins; nothing is linked until the player confirms in the UI.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Iterable, Optional

# Longest alias wins, so "super mario bros 3" beats "super mario bros".
ALIASES: dict[str, list[str]] = {
    "smb1": ["super mario bros", "smb1"],
    "smb_lost_levels": ["lost levels", "super mario bros 2 japan", "super mario bros 2 j", "smb2j",
                        "super mario bros for super players"],
    "smb2_usa": ["super mario bros 2 usa", "super mario bros 2 europe", "super mario bros 2 u",
                 "super mario bros 2"],
    "smb3": ["super mario bros 3", "smb3"],
    "smw": ["super mario world", "smw"],
    "yoshis_island": ["yoshi s island", "yoshis island", "super mario world 2"],
    "sml": ["super mario land"],
    "sml2": ["super mario land 2", "6 golden coins", "six golden coins"],
    "sm64": ["super mario 64", "sm64"],
    "sms": ["super mario sunshine", "gmse01", "gmsp01", "gmsj01"],
    "nsmb_ds": ["new super mario bros"],
    "sm64ds": ["super mario 64 ds"],
    "sm3dl": ["super mario 3d land"],
    "nsmb_wii": ["new super mario bros wii", "new super mario bros", "smne01", "smnp01", "smnj01"],
    "smg": ["super mario galaxy", "rmge01", "rmgp01", "rmgj01"],
    "smg2": ["super mario galaxy 2", "sb4e01", "sb4p01", "sb4j01"],
    "nsmbu": ["new super mario bros u", "new super mario bros"],
    "sm3dw": ["super mario 3d world"],
    "smo": ["super mario odyssey"],
    "smb_wonder": ["super mario bros wonder"],
    "sm3dw_bf": ["bowser s fury", "bowsers fury", "super mario 3d world bowser"],
    "smas": ["super mario all stars", "super mario collection"],
    "smas_smw": ["super mario all stars super mario world", "super mario all stars and super mario world"],
    "nslu": ["new super luigi u"],
    "nsmbud": ["new super mario bros u deluxe"],
    "sm3das": ["super mario 3d all stars"],
    # Paper Mario
    "paper_mario": ["paper mario", "mario story"],
    "ttyd": ["thousand year door", "paper mario rpg", "g8me01", "g8mp01", "g8mj01"],
    "super_paper_mario": ["super paper mario", "r8pe01", "r8pp01", "r8pj01"],
    "sticker_star": ["sticker star", "super seal"],
    "color_splash": ["color splash", "colour splash"],
    "origami_king": ["origami king"],
    "ttyd_nx": ["thousand year door"],
}
# words that rule a game out even when an alias matches
EXCLUDE: dict[str, list[str]] = {
    "smb2_usa": ["japan", "lost levels", "for super players", "smb2j"],
    "smb1": ["lost levels", "for super players"],
    "smw": ["yoshi", "super mario world 2", "all stars"],
    "nsmbu": ["deluxe", "luigi"],
    "smas": ["super mario world", "3d all stars", "25th"],
    "paper_mario": ["thousand year door", "super paper mario", "sticker star", "color splash",
                    "origami king", "paper jam"],
    "sms": ["paper"],
}
SKIP_DIRS = {"windows", "program files", "program files (x86)", "$recycle.bin", "system volume information",
             "appdata", "node_modules", ".git", "_coinblock", "_downloads",
             "_mariohub"}  # back-compat: the launcher's own folder before the rename
MAX_FILES = 50000


def normalise(name: str) -> str:
    stem = re.sub(r"\.(nkit\.)?[a-z0-9]{1,5}$", "", name.lower())
    stem = stem.replace("&", " and ").replace("'", " ")
    region = " ".join(re.findall(r"[\(\[]([^\)\]]*)[\)\]]", stem))
    base = re.sub(r"[\(\[][^\)\]]*[\)\]]", " ", stem)
    words = re.sub(r"[^a-z0-9]+", " ", base + " " + region)
    return " " + re.sub(r"\s+", " ", words).strip() + " "


# Region words in No-Intro / Redump names, and the region letter of GameCube/Wii disc IDs.
_REGION_WORDS = {
    "USA": ("usa", "us", "u", "america", "ntsc u", "en us"),
    "Europe": ("europe", "eur", "e", "pal", "australia", "uk", "germany", "france", "spain", "italy"),
    "Japan": ("japan", "jpn", "j", "jp"),
    "World": ("world",),
}
_DISC_ID = re.compile(r"([gr][a-z0-9]{2})([ejp])([0-9a-z][0-9])")


def detect_regions(name: str) -> list[str]:
    """The regions a dump's file name says it is for: some of USA, Europe, Japan, World.

    Uses the bracketed tags of No-Intro/Redump names ("(USA)", "(USA, Europe)",
    "(Europe) (En,Fr)") and GameCube/Wii disc IDs (GMSE01 = USA, G8MP01 = Europe).
    An empty list means the name doesn't say."""
    low = name.lower()
    found: list[str] = []
    for tag in re.findall(r"[\(\[]([^\)\]]*)[\)\]]", low):
        for part in re.split(r"\s*,\s*", tag.strip()):
            for region, words in _REGION_WORDS.items():
                if part in words and region not in found:
                    found.append(region)
        if found:
            return found
    stem = re.sub(r"\.[a-z0-9]{1,5}$", "", low)
    for word in re.sub(r"[^a-z0-9]+", " ", stem).split():
        m = _DISC_ID.fullmatch(word)
        if m:
            return [{"e": "USA", "p": "Europe", "j": "Japan"}[m.group(2)]]
    return []


def detect_region(name: str) -> str | None:
    r = detect_regions(name)
    return r[0] if r else None


def region_fits(found: list[str] | str | None, wanted: list[str] | None) -> bool | None:
    """True/False when both are known, None when either is unknown.
    A World dump counts as every region, and a port made for World takes any."""
    if isinstance(found, str):
        found = [found]
    if not found or not wanted:
        return None
    if "World" in found or "World" in wanted:
        return True
    return any(r in wanted for r in found)


def _has(text: str, phrase: str) -> bool:
    return f" {phrase} " in text


def match_file(path: Path, games: Iterable[dict[str, Any]]) -> Optional[str]:
    from .ingest import ext_of
    ext = ext_of(path)
    text = normalise(path.name)
    best: list[tuple[int, str]] = []
    for g in games:
        if ext not in [e.lower() for e in g.get("accepted_extensions", [])]:
            continue
        if any(_has(text, w) for w in EXCLUDE.get(g["id"], [])):
            continue
        hits = [len(a) for a in ALIASES.get(g["id"], []) if _has(text, a)]
        if hits:
            best.append((max(hits), g["id"]))
    if not best:
        return None
    best.sort(reverse=True)
    if len(best) > 1 and best[0][0] == best[1][0]:
        return None  # ambiguous
    return best[0][1]


def scan(root: str | Path, games: list[dict[str, Any]], max_depth: int = 6) -> dict[str, Any]:
    root = Path(root)
    exts = {e.lower() for g in games for e in g.get("accepted_extensions", [])}
    found: dict[str, list[dict[str, Any]]] = {}
    keys: list[str] = []
    seen = 0
    base_depth = len(root.parts)
    truncated = False
    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).parts) - base_depth
        dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIRS and not d.startswith(".")]
        if depth >= max_depth:
            dirnames[:] = []
        for f in filenames:
            seen += 1
            if seen > MAX_FILES:
                truncated = True
                break
            low = f.lower()
            if low == "prod.keys":
                keys.append(str(Path(dirpath) / f))
                continue
            p = Path(dirpath) / f
            from .ingest import ext_of
            if ext_of(p) not in exts and not low.endswith(".zip"):
                continue
            gid = match_file(p, games) if not low.endswith(".zip") else match_zip_name(p, games)
            if gid:
                try:
                    size = p.stat().st_size
                except OSError:
                    continue
                found.setdefault(gid, []).append({"path": str(p), "name": f, "size": size})
        if truncated:
            break
    # one proposal per game: prefer the biggest file (full dump over a stub/patch)
    matches = []
    for g in games:
        lst = found.get(g["id"])
        if lst:
            lst.sort(key=lambda x: -x["size"])
            matches.append({"game_id": g["id"], "title": g["title"], **lst[0], "others": len(lst) - 1,
                            "regions": detect_regions(lst[0]["name"])})
    return {"matches": matches, "keys": keys, "files_seen": min(seen, MAX_FILES), "truncated": truncated}


def match_zip_name(path: Path, games: Iterable[dict[str, Any]]) -> Optional[str]:
    """A zipped cartridge dump: match by name, trying each game's first extension."""
    games = list(games)
    stem = path.name[:-4]
    hits = []
    for g in games:
        for e in g.get("accepted_extensions", [])[:1]:
            gid = match_file(Path(stem + e), [g])
            if gid:
                hits.append(gid)
    if len(hits) == 1:
        return hits[0]
    # several games accept the guessed extension (e.g. NES titles): rerun across all of them
    if hits:
        cand = [g for g in games if g["id"] in hits]
        exts = {g["accepted_extensions"][0] for g in cand}
        if len(exts) == 1:
            return match_file(Path(stem + exts.pop()), cand)
    return None
