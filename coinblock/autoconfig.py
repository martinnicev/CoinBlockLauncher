"""Controller and fullscreen setup for emulators.

Automatic for:
    RetroArch - sets fullscreen and controller auto-detection in retroarch.cfg
                (RetroArch then maps most pads from its own autoconfig profiles).
    Dolphin   - portable installs only: writes a GameCube pad and a Wii Remote +
                Nunchuk layout for an Xbox-style (XInput) controller, player 1.
Guided (steps shown in the app) for Cemu, melonDS, Azahar and Ryujinx, whose
controller files are tied to a specific device ID.

Existing files are backed up as <name>.coinblock.bak before they are changed
(back-compat: an older <name>.mariohub.bak backup counts as the original).
Without overwrite=True, an existing Dolphin profile is left alone.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

GUIDED: dict[str, list[str]] = {
    "cemu": ["Open Cemu > Options > Input settings.",
             "Emulate: Wii U GamePad. API: XInput (Xbox pads) or SDLController (others). Pick your controller.",
             "Press Save (profile name: anything)."],
    "melonds": ["Open melonDS > Config > Input and hotkeys.",
                "Choose your controller under Joystick, then click each button and press it on the pad."],
    "azahar": ["Open Azahar > Emulation > Configure > Controls.",
               "Press Auto Map and pick your controller."],
    "ryujinx": ["Open the emulator > Options > Settings > Input.",
                "Player 1: pick your controller under Input Device, keep the default layout, press Save."],
}

# --- RetroArch ---
RETROARCH_KEYS = {
    "video_fullscreen": "true",
    "input_autodetect_enable": "true",
}

# --- Dolphin (XInput names as Dolphin's XInput backend reports them) ---
XI = "XInput/0/Gamepad"
DOLPHIN_GCPAD = f"""[GCPad1]
Device = {XI}
Buttons/A = `Button A`
Buttons/B = `Button B`
Buttons/X = `Button X`
Buttons/Y = `Button Y`
Buttons/Z = `Shoulder R`
Buttons/Start = Start
Main Stick/Up = `Left Y+`
Main Stick/Down = `Left Y-`
Main Stick/Left = `Left X-`
Main Stick/Right = `Left X+`
C-Stick/Up = `Right Y+`
C-Stick/Down = `Right Y-`
C-Stick/Left = `Right X-`
C-Stick/Right = `Right X+`
Triggers/L = `Trigger L`
Triggers/R = `Trigger R`
Triggers/L-Analog = `Trigger L`
Triggers/R-Analog = `Trigger R`
D-Pad/Up = `Pad N`
D-Pad/Down = `Pad S`
D-Pad/Left = `Pad W`
D-Pad/Right = `Pad E`
Rumble/Motor = Motor
"""

DOLPHIN_WIIMOTE = f"""[Wiimote1]
Device = {XI}
Source = 1
Buttons/A = `Button A`
Buttons/B = `Trigger R`
Buttons/1 = `Button X`
Buttons/2 = `Button Y`
Buttons/- = Back
Buttons/+ = Start
Buttons/Home = Guide
D-Pad/Up = `Pad N`
D-Pad/Down = `Pad S`
D-Pad/Left = `Pad W`
D-Pad/Right = `Pad E`
IR/Up = `Right Y+`
IR/Down = `Right Y-`
IR/Left = `Right X-`
IR/Right = `Right X+`
Shake/X = `Button B`
Shake/Y = `Button B`
Shake/Z = `Button B`
Extension = Nunchuk
Nunchuk/Buttons/C = `Shoulder L`
Nunchuk/Buttons/Z = `Trigger L`
Nunchuk/Stick/Up = `Left Y+`
Nunchuk/Stick/Down = `Left Y-`
Nunchuk/Stick/Left = `Left X-`
Nunchuk/Stick/Right = `Left X+`
Nunchuk/Shake/X = `Thumb L`
Nunchuk/Shake/Y = `Thumb L`
Nunchuk/Shake/Z = `Thumb L`
Rumble/Motor = Motor
"""

DOLPHIN_LAYOUT = ("Xbox-style pad. GameCube: buttons as labelled, RB = Z. Wii: A = A, RT = B, "
                  "B = shake/spin, X/Y = 1/2, left stick = Nunchuk, LB/LT = C/Z, right stick = pointer.")


def _backup(p: Path) -> None:
    if p.exists():
        bak = p.with_name(p.name + ".coinblock.bak")
        # back-compat: a backup made before the rename (.mariohub.bak) already holds the original
        if not bak.exists() and not p.with_name(p.name + ".mariohub.bak").exists():
            shutil.copy2(p, bak)


def set_cfg_values(cfg: Path, values: dict[str, str]) -> list[str]:
    """Set `key = "value"` lines in a RetroArch-style cfg, keeping everything else. Returns changed keys."""
    lines = cfg.read_text(encoding="utf-8", errors="replace").splitlines() if cfg.exists() else []
    seen, changed = set(), []
    for i, ln in enumerate(lines):
        key = ln.split("=", 1)[0].strip()
        if key in values:
            seen.add(key)
            new = f'{key} = "{values[key]}"'
            if ln.strip() != new:
                lines[i] = new
                changed.append(key)
    for k, v in values.items():
        if k not in seen:
            lines.append(f'{k} = "{v}"')
            changed.append(k)
    if changed:
        _backup(cfg)
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return changed


def dolphin_user_dir(exe: Path, owned: bool) -> Path | None:
    """Portable User folder, or None when Dolphin keeps its settings elsewhere."""
    if (exe.parent / "portable.txt").exists():
        return exe.parent / "User"
    if owned:  # installed by CoinBlock Launcher: portable mode is safe to switch on
        (exe.parent / "portable.txt").write_text("", encoding="utf-8")
        return exe.parent / "User"
    return None


def configure(rt: str, exe: Path, owned: bool = False, overwrite: bool = False) -> dict[str, Any]:
    """Set up fullscreen + controller. owned = CoinBlock Launcher installed this emulator itself."""
    if rt == "retroarch":
        changed = set_cfg_values(exe.parent / "retroarch.cfg", RETROARCH_KEYS)
        return {"auto": True, "done": True, "changed": changed,
                "message": "RetroArch: fullscreen on, controllers detected automatically.",
                "steps": []}
    if rt == "dolphin":
        user = dolphin_user_dir(exe, owned)
        if user is None:
            return {"auto": False, "done": False,
                    "message": "This Dolphin keeps its settings outside its folder, so CoinBlock Launcher won't touch them.",
                    "steps": ["Open Dolphin > Controllers. Port 1: Standard Controller > Configure, Device: your pad.",
                              "Wii Remote 1: Emulated Wii Remote > Configure, Extension: Nunchuk."]}
        cfgdir = user / "Config"
        cfgdir.mkdir(parents=True, exist_ok=True)
        wrote = []
        for name, body in (("GCPadNew.ini", DOLPHIN_GCPAD), ("WiimoteNew.ini", DOLPHIN_WIIMOTE)):
            p = cfgdir / name
            if p.exists() and not overwrite:
                continue
            _backup(p)
            p.write_text(body, encoding="utf-8")
            wrote.append(name)
        msg = "Dolphin: controller layout written." if wrote else "Dolphin already has a controller layout (kept)."
        return {"auto": True, "done": bool(wrote), "message": msg, "layout": DOLPHIN_LAYOUT, "steps": []}
    return {"auto": False, "done": False, "message": "", "steps": GUIDED.get(rt, [])}


def is_auto(rt: str) -> bool:
    return rt in ("retroarch", "dolphin")
