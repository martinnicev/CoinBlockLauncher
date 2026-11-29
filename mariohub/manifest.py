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
