"""Loading and validating manifest/games_manifest.json."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import paths

ERA_GROUPS = {
    "2d_classics": "2D Classics",
    "n64_gc": "N64 & GC",
    "ds_3ds": "DS & 3DS",
    "wii_wiiu": "Wii & Wii U",
    "switch": "Switch",
}

SERIES = {
    "mario": "Super Mario",
    "paper_mario": "Paper Mario",
}

# Every game id the default manifest held up to 1.7.0. A manifest from those versions has no
# _meta.known_ids, so these count as already offered: one the player removed stays removed.
LEGACY_IDS = frozenset((
    "smb1", "smb_lost_levels", "smb2_usa", "smb3", "smw", "yoshis_island", "smas", "smas_smw", "sml", "sml2",
    "sm64", "sms", "nsmb_ds", "sm64ds", "sm3dl", "nsmb_wii", "smg", "smg2", "nsmbu", "sm3dw", "nslu",
    "smo", "smb_wonder", "sm3dw_bf", "nsmbud", "sm3das",
))

# Optional keys a newer default manifest adds to existing games during an upgrade.
BACKFILL_KEYS = ("series", "cover_art")

REQUIRED_GAME_KEYS = (
    "id", "title", "platform", "era_group", "release_year",
    "accepted_extensions", "expected_sha256", "requires_prod_keys",
    "native_port", "emulator_fallback",
)
REQUIRED_NATIVE_KEYS = (
    "executable_path", "build_tool_path", "build_args_template",
    "launch_args_template", "mod_folder",
)
REQUIRED_EMU_KEYS = ("runner_type", "executable_path", "core_path", "args_template")


class ManifestError(ValueError):
    pass


@dataclass
class Manifest:
    data: dict[str, Any]
    path: Path

    @property
    def games(self) -> list[dict[str, Any]]:
        return self.data.get("games", [])

    def get(self, game_id: str) -> dict[str, Any]:
        for g in self.games:
            if g["id"] == game_id:
                return g
        raise KeyError(game_id)


def normalise_hashes(value: Any) -> list[str]:
    """expected_sha256 may be "", a string, or a list of strings."""
    if not value:
        return []
    if isinstance(value, str):
        value = [value]
    out = []
    for h in value:
        h = str(h).strip().lower()
        if h and not h.startswith("<"):  # ignore "<placeholder>" style values
            out.append(h)
    return out


def validate(data: dict[str, Any]) -> list[str]:
    """Return a list of human readable problems (empty list == valid)."""
    problems: list[str] = []
    games = data.get("games")
    if not isinstance(games, list) or not games:
        return ["manifest has no 'games' list"]
    seen: set[str] = set()
    for i, g in enumerate(games):
        where = f"games[{i}] ({g.get('id', '?')})"
        for k in REQUIRED_GAME_KEYS:
            if k not in g:
                problems.append(f"{where}: missing '{k}'")
        gid = g.get("id")
        if gid in seen:
            problems.append(f"{where}: duplicate id")
        seen.add(gid)
        if g.get("era_group") not in ERA_GROUPS:
            problems.append(f"{where}: unknown era_group '{g.get('era_group')}'")
        if "series" in g and g["series"] not in SERIES:
            problems.append(f"{where}: unknown series '{g.get('series')}'")
        art = g.get("cover_art")
        if art is not None and not (isinstance(art, dict) and isinstance(art.get("system"), str)
                                    and isinstance(art.get("names"), list)
                                    and all(isinstance(n, str) and n for n in art["names"])):
            problems.append(f"{where}: cover_art must be null or {{'system': str, 'names': [str, ...]}}")
        exts = g.get("accepted_extensions", [])
        if not isinstance(exts, list) or not all(isinstance(e, str) and e.startswith(".") for e in exts):
            problems.append(f"{where}: accepted_extensions must be a list like ['.sfc']")
        for h in normalise_hashes(g.get("expected_sha256")):
            if len(h) != 64 or any(c not in "0123456789abcdef" for c in h):
                problems.append(f"{where}: bad sha256 '{h}'")
        np_ = g.get("native_port")
        if isinstance(np_, dict):
            for k in REQUIRED_NATIVE_KEYS:
                if k not in np_:
                    problems.append(f"{where}: native_port missing '{k}'")
        elif np_ is not None:
            problems.append(f"{where}: native_port must be an object or null")
        emu = g.get("emulator_fallback")
        if isinstance(emu, dict):
            for k in REQUIRED_EMU_KEYS:
                if k not in emu:
                    problems.append(f"{where}: emulator_fallback missing '{k}'")
        elif emu is not None:
            problems.append(f"{where}: emulator_fallback must be an object or null")
    return problems


def load(path: Path | None = None) -> Manifest:
    path = path or paths.manifest_path()
    if not path.exists():
        raise ManifestError(f"Manifest not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"Manifest is not valid JSON: {exc}") from exc
    problems = validate(data)
    if problems:
        raise ManifestError("Manifest problems:\n  " + "\n  ".join(problems))
    return Manifest(data=data, path=path)


def merge_new_games(user: dict[str, Any], bundled: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Bring a player's manifest up to date with a newer default one, without touching their edits.

    * Games the default adds (e.g. the Paper Mario titles) are inserted after the game
      they follow in the default order. A game the player deleted on purpose is not
      brought back: ids CoinBlock Launcher has offered before are remembered in _meta.known_ids.
    * Optional keys a newer version introduced (BACKFILL_KEYS) are filled in on existing
      games only when the player's entry doesn't have them yet.

    Returns (merged manifest, ids added). The input dicts are not modified.
    """
    import copy

    out = copy.deepcopy(user)
    games = out.get("games")
    bgames = bundled.get("games") or []
    if not isinstance(games, list):
        return out, []
    meta = out.setdefault("_meta", {}) if isinstance(out.get("_meta", {}), dict) else {}
    have = {g.get("id") for g in games if isinstance(g, dict)}
    known = set(meta.get("known_ids") or (have | LEGACY_IDS))
    by_id = {g["id"]: g for g in bgames if isinstance(g, dict) and "id" in g}

    for g in games:
        if not isinstance(g, dict):
            continue
        src = by_id.get(g.get("id"))
        if src:
            for k in BACKFILL_KEYS:
                if (k not in g or g[k] is None) and src.get(k) is not None:
                    g[k] = copy.deepcopy(src[k])

    added: list[str] = []
    for i, bg in enumerate(bgames):
        gid = bg.get("id")
        if gid in have or gid in known:
            continue
        pos = len(games)
        for prev in reversed(bgames[:i]):  # after the nearest earlier default game the player has
            idx = next((j for j, g in enumerate(games) if isinstance(g, dict) and g.get("id") == prev.get("id")), None)
            if idx is not None:
                pos = idx + 1
                break
        games.insert(pos, copy.deepcopy(bg))
        have.add(gid)
        added.append(gid)

    for k, v in (bundled.get("_meta") or {}).items():
        meta.setdefault(k, v)
    meta["known_ids"] = sorted(known | set(by_id))
    out["_meta"] = meta
    return out, added
