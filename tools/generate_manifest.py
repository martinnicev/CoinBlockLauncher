"""Regenerates manifest/games_manifest.json with CoinBlock Launcher's default layout.

You normally edit games_manifest.json by hand. Run this only to reset it:
    python tools/generate_manifest.py            (refuses to overwrite)
    python tools/generate_manifest.py --force

Honesty rules baked into the defaults:
  * expected_sha256 is empty for every title. Fill in hashes from your own
    verified dump or a trusted DAT if you want strict verification.
  * native_port.status is "community" only for well-known open-source PC
    ports; everything else is "placeholder" = a slot you can point at a
    port/recompilation you build or obtain yourself. Placeholder names are
    hints, NOT claims that such a project exists.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "manifest" / "games_manifest.json"

RA = "emulators/RetroArch/retroarch.exe"
RA_ARGS = ["-L", "{core}", "{rom}", "-f"]


def retroarch(core: str, notes: str = "") -> dict:
    return {
        "runner_type": "retroarch",
        "executable_path": RA,
        "core_path": f"emulators/RetroArch/cores/{core}",
        "args_template": RA_ARGS,
        "notes": notes or f"RetroArch with the {core} core. -f starts fullscreen.",
    }


DOLPHIN = {
    "runner_type": "dolphin",
    "executable_path": "emulators/Dolphin/Dolphin.exe",
    "core_path": "",
    "args_template": ["-b", "-C", "Dolphin.Display.Fullscreen=True", "-e", "{rom}"],
    "notes": "-b exits Dolphin when emulation stops so CoinBlock Launcher regains focus. Put an empty portable.txt next to Dolphin.exe to keep its settings in that folder.",
}
CEMU = {
    "runner_type": "cemu",
    "executable_path": "emulators/Cemu/Cemu.exe",
    "core_path": "",
    "args_template": ["-f", "-g", "{rom}"],
    "notes": "Cemu needs your own console's keys.txt in its folder for encrypted .wud/.wux dumps (not supplied). Loose title folders: link the code/*.rpx file; CoinBlock Launcher references it in place.",
}
MELONDS = {
    "runner_type": "melonds",
    "executable_path": "emulators/melonDS/melonDS.exe",
    "core_path": "",
    "args_template": ["-f", "{rom}"],
    "notes": "melonDS runs with its built-in FreeBIOS; if you prefer real BIOS/firmware, dump them from your own DS and set them in melonDS.",
}
AZAHAR = {
    "runner_type": "azahar",
    "executable_path": "emulators/Azahar/azahar.exe",
    "core_path": "",
    "args_template": ["-f", "{rom}"],
    "notes": "Azahar (Citra lineage). Needs a decrypted dump of your own cartridge. If your build names the exe differently (e.g. citra-qt.exe), change executable_path.",
}
RYUJINX = {
    "runner_type": "ryujinx",
    "executable_path": "emulators/Ryujinx/Ryujinx.exe",
    "core_path": "",
    "args_template": ["--fullscreen", "{rom}"],
    "keys_install_dir": "emulators/Ryujinx/portable/system",
    "notes": "Ryujinx-family emulator in portable mode (create a 'portable' folder next to the exe). CoinBlock Launcher copies the prod.keys you linked into portable/system before launch. For other Switch emulators change executable_path, args_template and keys_install_dir.",
}


def native(gid: str, status: str, hint: str, notes: str, exe: str | None = None,
           launch: list | None = None, build_tool: str = "", build_args: list | None = None) -> dict:
    return {
        "status": status,
        "project_hint": hint,
        "executable_path": exe or f"native_ports/{gid}/{gid}.exe",
        "build_tool_path": build_tool,
        "build_args_template": build_args or [],
        "launch_args_template": launch if launch is not None else [],
        "mod_folder": f"native_ports/{gid}/mods",
        "notes": notes,
    }


PLACEHOLDER_NOTE = ("User-configurable slot. No verified native port/recomp is assumed; point "
                    "executable_path (and optionally build_tool_path) at one you build or obtain "
                    "legally. Until then CoinBlock Launcher uses the emulator fallback.")


# Box art is never shipped. With "Download covers" on, CoinBlock Launcher fetches it at runtime
# from the libretro-thumbnails project (No-Intro / Redump names, tried in order).
LT_SYSTEM = {
    "NES": "Nintendo_-_Nintendo_Entertainment_System",
    "Famicom Disk System": "Nintendo_-_Family_Computer_Disk_System",
    "SNES": "Nintendo_-_Super_Nintendo_Entertainment_System",
    "Game Boy": "Nintendo_-_Game_Boy",
    "Nintendo 64": "Nintendo_-_Nintendo_64",
    "GameCube": "Nintendo_-_GameCube",
    "Nintendo DS": "Nintendo_-_Nintendo_DS",
    "Nintendo 3DS": "Nintendo_-_Nintendo_3DS",
    "Wii": "Nintendo_-_Wii",
    "Wii U": "Nintendo_-_Wii_U",
}
COVERS: dict[str, list[str]] = {
    "smb1": ["Super Mario Bros. (World)"],
    "smb_lost_levels": ["Super Mario Bros. 2 (Japan) (En)"],
    "smb2_usa": ["Super Mario Bros. 2 (USA)"],
    "smb3": ["Super Mario Bros. 3 (USA)"],
    "smw": ["Super Mario World (USA)"],
    "yoshis_island": ["Super Mario World 2 - Yoshi's Island (USA)"],
    "smas": ["Super Mario All-Stars (USA)"],
    "smas_smw": ["Super Mario All-Stars + Super Mario World (USA)"],
    "sml": ["Super Mario Land (World)"],
    "sml2": ["Super Mario Land 2 - 6 Golden Coins (USA, Europe)"],
    "sm64": ["Super Mario 64 (USA)"],
    "sms": ["Super Mario Sunshine (USA)"],
    "nsmb_ds": ["New Super Mario Bros. (USA)"],
    "sm64ds": ["Super Mario 64 DS (USA)"],
    "sm3dl": ["Super Mario 3D Land (USA) (En,Fr,Es)"],
    "nsmb_wii": ["New Super Mario Bros. Wii (USA)"],
    "smg": ["Super Mario Galaxy (USA)"],
    "smg2": ["Super Mario Galaxy 2 (USA)"],
    "nsmbu": ["New Super Mario Bros. U + New Super Luigi U (USA) (En,Fr,Es)",
              "New Super Mario Bros. U (Europe) (En,Fr,De,Es,It,Nl,Pt,Ru)"],
    "sm3dw": ["Super Mario 3D World (USA)"],
    "nslu": ["New Super Mario Bros. U + New Super Luigi U (USA) (En,Fr,Es)"],
    "paper_mario": ["Paper Mario (USA)"],
    "ttyd": ["Paper Mario - The Thousand-Year Door (USA)"],
    "super_paper_mario": ["Super Paper Mario (USA)"],
    "sticker_star": ["Paper Mario - Sticker Star (USA) (En,Fr,Es)"],
    "color_splash": ["Paper Mario - Color Splash (USA) (En,Fr,Es)"],
}
# libretro-thumbnails has no Switch set: these use the cover file of the game's English
# Wikipedia article. NSMBU Deluxe and the 2024 TTYD have no cover of their own there, so they
# use the original's box art / key art.
WIKI_COVERS = {
    "smo": ["Super_Mario_Odyssey.jpg"],
    "smb_wonder": ["Mariowonder.png"],
    "sm3dw_bf": ["Bowser's_Fury_cover.jpg"],
    "nsmbud": ["New_Super_Mario_Bros._U_box_art.png"],
    "sm3das": ["Super_Mario_3D_All_Stars.jpg"],
    "origami_king": ["Paper_Mario_The_Origami_King.jpg"],
    "ttyd_nx": ["Paper_Mario_The_Thousand-Year_Door_(artwork).jpg"],
}


def cover_art(gid: str, platform: str) -> dict | None:
    if gid in WIKI_COVERS:
        return {"source": "wikipedia", "system": "wikipedia", "names": WIKI_COVERS[gid]}
    names = COVERS.get(gid)
    system = LT_SYSTEM.get(platform)
    if not names or not system:
        return None
    return {"source": "libretro-thumbnails", "system": system, "names": names}


def g(gid, title, platform, era, year, exts, emu, nat, keys=False, notes="", series="mario"):
    return {
        "id": gid,
        "title": title,
        "platform": platform,
        "era_group": era,
        "series": series,
        "release_year": year,
        "accepted_extensions": exts,
        "expected_sha256": "",
        "requires_prod_keys": keys,
        "native_port": nat,
        "emulator_fallback": emu,
        "cover_art": cover_art(gid, platform),
        "notes": notes,
    }


NES = [".nes"]
SNES = [".sfc", ".smc"]
GB = [".gb", ".gbc"]
N64 = [".z64", ".n64", ".v64"]
GC = [".iso", ".gcm", ".rvz", ".gcz", ".ciso", ".wia"]
NDS = [".nds"]
N3DS = [".3ds", ".cci", ".cxi", ".3dsx"]
WII = [".iso", ".wbfs", ".rvz", ".wia", ".ciso", ".gcz"]
WIIU = [".wud", ".wux", ".wua", ".rpx"]
NX = [".nsp", ".xci", ".nsz", ".xcz"]


def games() -> list[dict]:
    P = "placeholder"
    return [
        # ---------------- 2D Classics
        g("smb1", "Super Mario Bros.", "NES", "2d_classics", 1985, NES, retroarch("mesen_libretro.dll"),
          native("smb1", P, "NES static recompilation (e.g. an 'nesrecomp'-style project; name unverified)", PLACEHOLDER_NOTE,
                 launch=["{rom}"])),
        g("smb_lost_levels", "Super Mario Bros.: The Lost Levels", "Famicom Disk System", "2d_classics", 1986,
          [".fds", ".nes"],
          retroarch("mesen_libretro.dll", "Mesen core. .fds dumps need the FDS BIOS (disksys.rom) dumped from your own hardware in RetroArch's system folder - not supplied."),
          native("smb_lost_levels", P, "NES/FDS static recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        g("smb2_usa", "Super Mario Bros. 2", "NES", "2d_classics", 1988, NES, retroarch("mesen_libretro.dll"),
          native("smb2_usa", P, "NES static recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"]),
          notes="The USA/Europe release."),
        g("smb3", "Super Mario Bros. 3", "NES", "2d_classics", 1988, NES, retroarch("mesen_libretro.dll"),
          native("smb3", P, "NES static recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        g("smw", "Super Mario World", "SNES", "2d_classics", 1990, SNES, retroarch("snes9x_libretro.dll"),
          native("smw", "community",
                 "Open-source reverse-engineered PC port of SMW (e.g. snesrev 'smw'; also referred to as a SuperMarioWorld recomp)",
                 "Build or obtain the port yourself. It reads data from YOUR smw.sfc at runtime. Check the port's README for its exact exe name and arguments and edit them here.",
                 launch=["{rom}"])),
        g("yoshis_island", "Super Mario World 2: Yoshi's Island", "SNES", "2d_classics", 1995, SNES,
          retroarch("snes9x_libretro.dll", "Snes9x core (handles the Super FX 2 chip)."),
          native("yoshis_island", P, "SNES port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        g("smas", "Super Mario All-Stars", "SNES", "2d_classics", 1993, SNES, retroarch("snes9x_libretro.dll"),
          native("smas", P, "Super Mario All-Stars PC port (Darhkfox), one-click install in the app",
                 "The PC port reads the 1993 USA cartridge (Super Mario All-Stars (USA).sfc). CoinBlock Launcher puts your linked dump next to it.",
                 exe="native_ports/smas/SuperMarioAllStars.exe", launch=[]),
          notes="Super Mario Bros., The Lost Levels, Super Mario Bros. 2 and 3 on one cartridge."),
        g("smas_smw", "Super Mario All-Stars + Super Mario World", "SNES", "2d_classics", 1994,
          SNES, retroarch("snes9x_libretro.dll"),
          native("smas_smw", P, "No native PC port of this cartridge is known", PLACEHOLDER_NOTE, launch=["{rom}"]),
          notes="The 1994 cartridge with Super Mario World added. The All-Stars PC ports read the plain All-Stars cartridge, not this one."),
        g("sml", "Super Mario Land", "Game Boy", "2d_classics", 1989, GB, retroarch("gambatte_libretro.dll"),
          native("sml", P, "Game Boy port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        g("sml2", "Super Mario Land 2: 6 Golden Coins", "Game Boy", "2d_classics", 1992, GB, retroarch("gambatte_libretro.dll"),
          native("sml2", P, "Game Boy port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        # ---------------- N64 & GameCube
        g("sm64", "Super Mario 64", "Nintendo 64", "n64_gc", 1996, N64, retroarch("mupen64plus_next_libretro.dll"),
          native("sm64", "community",
                 "sm64coopdx / sm64ex-family PC ports (built from the decompilation); a 'super-mario-64-recomp' slot also fits here",
                 "These ports extract assets from YOUR US .z64 ROM (they usually ask for baserom.us.z64 on first launch or at build time). Drop the built port into native_ports/sm64/ and set executable_path. If you use a build script, set build_tool_path and keep {rom} in build_args_template.",
                 exe="native_ports/sm64/sm64coopdx.exe")),
        g("sms", "Super Mario Sunshine", "GameCube", "n64_gc", 2002, GC, DOLPHIN,
          native("sms", P, "GameCube decompilation/port (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        # ---------------- DS & 3DS
        g("nsmb_ds", "New Super Mario Bros.", "Nintendo DS", "ds_3ds", 2006, NDS, MELONDS,
          native("nsmb_ds", P, "DS port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        g("sm64ds", "Super Mario 64 DS", "Nintendo DS", "ds_3ds", 2004, NDS, MELONDS,
          native("sm64ds", P, "DS port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        g("sm3dl", "Super Mario 3D Land", "Nintendo 3DS", "ds_3ds", 2011, N3DS, AZAHAR,
          native("sm3dl", P, "3DS port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        # ---------------- Wii & Wii U
        g("nsmb_wii", "New Super Mario Bros. Wii", "Wii", "wii_wiiu", 2009, WII, DOLPHIN,
          native("nsmb_wii", P, "NSMB Wii recompilation (name/availability unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        g("smg", "Super Mario Galaxy", "Wii", "wii_wiiu", 2007, WII, DOLPHIN,
          native("smg", P, "Wii port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        g("smg2", "Super Mario Galaxy 2", "Wii", "wii_wiiu", 2010, WII, DOLPHIN,
          native("smg2", P, "Wii port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        g("nsmbu", "New Super Mario Bros. U", "Wii U", "wii_wiiu", 2012, WIIU, CEMU,
          native("nsmbu", P, "Wii U port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        g("sm3dw", "Super Mario 3D World", "Wii U", "wii_wiiu", 2013, WIIU, CEMU,
          native("sm3dw", P, "Wii U port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"])),
        g("nslu", "New Super Luigi U", "Wii U", "wii_wiiu", 2013, WIIU, CEMU,
          native("nslu", P, "No native PC port is known", PLACEHOLDER_NOTE, launch=["{rom}"]),
          notes="The standalone disc or the add-on for New Super Mario Bros. U; link the dump you made."),
        # ---------------- Switch
        g("smo", "Super Mario Odyssey", "Nintendo Switch", "switch", 2017, NX, RYUJINX,
          native("smo", P, "Switch static recompilation (e.g. 'super-odyssey-pc-recomp' / 'SwitchRecomp'; names unverified)",
                 PLACEHOLDER_NOTE + " Switch recomps typically need your prod.keys: use {keys} in the templates.",
                 launch=["{rom}"], build_args=["--input", "{rom}", "--keys", "{keys}", "--out", "{exe_dir}"]),
          keys=True),
        g("smb_wonder", "Super Mario Bros. Wonder", "Nintendo Switch", "switch", 2023, NX, RYUJINX,
          native("smb_wonder", P, "Switch static recompilation (e.g. 'SuperWonders' / 'SwitchRecomp'; names unverified)",
                 PLACEHOLDER_NOTE + " Switch recomps typically need your prod.keys: use {keys} in the templates.",
                 launch=["{rom}"], build_args=["--input", "{rom}", "--keys", "{keys}", "--out", "{exe_dir}"]),
          keys=True),
        g("sm3dw_bf", "Super Mario 3D World + Bowser's Fury", "Nintendo Switch", "switch", 2021, NX, RYUJINX,
          native("sm3dw_bf", P, "Switch static recompilation (e.g. 'SwitchRecomp'; unverified)",
                 PLACEHOLDER_NOTE + " Switch recomps typically need your prod.keys: use {keys} in the templates.",
                 launch=["{rom}"], build_args=["--input", "{rom}", "--keys", "{keys}", "--out", "{exe_dir}"]),
          keys=True),
        g("nsmbud", "New Super Mario Bros. U Deluxe", "Nintendo Switch", "switch", 2019, NX, RYUJINX,
          native("nsmbud", P, "No native PC port of the Switch version is known (the NSMBU Recomp is for the Wii U disc)",
                 PLACEHOLDER_NOTE, launch=["{rom}"]),
          keys=True, notes="Includes New Super Luigi U."),
        g("sm3das", "Super Mario 3D All-Stars", "Nintendo Switch", "switch", 2020, NX, RYUJINX,
          native("sm3das", P, "No native PC port of the collection is known", PLACEHOLDER_NOTE, launch=["{rom}"]),
          keys=True, notes="Super Mario 64, Sunshine and Galaxy. The PC ports of those games need the original N64/GameCube/Wii dumps, not this collection."),
        # ---------------- Paper Mario (series="paper_mario"; sorted into their console's era tab)
        g("paper_mario", "Paper Mario", "Nintendo 64", "n64_gc", 2000, N64, retroarch("mupen64plus_next_libretro.dll"),
          native("paper_mario", "community", "PaperBoat (Harbour Masters, from the Paper Mario DX decompilation); one-click install in the app",
                 "PaperBoat reads YOUR US .z64 (it asks for it on first start and extracts the assets once). Its README lists the supported dump's SHA-1.",
                 exe="native_ports/paper_mario/Paperboat.exe"),
          series="paper_mario"),
        g("ttyd", "Paper Mario: The Thousand-Year Door", "GameCube", "n64_gc", 2004, GC, DOLPHIN,
          native("ttyd", "community", "Paper Cut (native port from the TTYD decompilation); one-click install in the app",
                 "Paper Cut plays the JP, US and EU discs. Add your own disc image in its launcher.",
                 exe="native_ports/ttyd/Paper Cut.exe"),
          series="paper_mario", notes="The 2004 GameCube original. The 2024 Switch remake is its own card."),
        g("super_paper_mario", "Super Paper Mario", "Wii", "wii_wiiu", 2007, WII, DOLPHIN,
          native("super_paper_mario", P, "Wii port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"]),
          series="paper_mario"),
        g("sticker_star", "Paper Mario: Sticker Star", "Nintendo 3DS", "ds_3ds", 2012, N3DS, AZAHAR,
          native("sticker_star", P, "3DS port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"]),
          series="paper_mario"),
        g("color_splash", "Paper Mario: Color Splash", "Wii U", "wii_wiiu", 2016, WIIU, CEMU,
          native("color_splash", P, "Wii U port/recompilation (unverified)", PLACEHOLDER_NOTE, launch=["{rom}"]),
          series="paper_mario"),
        g("origami_king", "Paper Mario: The Origami King", "Nintendo Switch", "switch", 2020, NX, RYUJINX,
          native("origami_king", P, "No native PC port is known", PLACEHOLDER_NOTE, launch=["{rom}"]),
          keys=True, series="paper_mario"),
        g("ttyd_nx", "Paper Mario: The Thousand-Year Door (Switch)", "Nintendo Switch", "switch", 2024, NX, RYUJINX,
          native("ttyd_nx", P, "No native PC port of the remake is known (Paper Cut is for the GameCube disc)",
                 PLACEHOLDER_NOTE, launch=["{rom}"]),
          keys=True, series="paper_mario", notes="The 2024 remake."),
    ]


def manifest() -> dict:
    return {
        "_meta": {
            "schema_version": 1,
            "about": "CoinBlock Launcher game manifest. Bring Your Own Files: CoinBlock Launcher ships no ROMs, disc images, BIOS, keys or game assets.",
            "series": "mario = mainline platformers; paper_mario = the Paper Mario RPGs. Optional; missing = mario.",
            "cover_art": "Optional. Where 'Download covers' looks for box art at runtime (libretro-thumbnails Named_Boxarts, names tried in order; system 'wikipedia' = file names on upload.wikimedia.org/wikipedia/en/). Nothing is shipped; a cover.png you put in user_files/<id>/ always wins.",
            "paths": "Relative paths resolve against the folder that contains CoinBlockLauncher.exe. %ENV% variables and ~ are expanded.",
            "tokens": "{rom} {rom_dir} {rom_name} {game_id} {game_dir} {save_dir} {keys} {keys_dir} {exe} {exe_dir} {core} {mod_folder} {base}",
            "expected_sha256": "Empty = no reference hash; dumps are recorded but not verified. Add one hash or a list of hashes for strict checking.",
            "native_port.status": "community = known open-source PC port you supply yourself; placeholder = configurable slot, project names are hints only.",
        },
        "games": games(),
    }


if __name__ == "__main__":
    if OUT.exists() and "--force" not in sys.argv:
        print(f"{OUT} exists; use --force to overwrite")
        sys.exit(1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(manifest(), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT} ({len(games())} games)")
