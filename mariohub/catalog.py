"""Where to get each emulator and native port, how to set it up, and what it needs.

Every link points at the project's OWN official page or release. Nothing here
points at games, BIOS, firmware or keys, and the installer never downloads any.

Checked 2026-11-28 against the official pages named in `requirements_source`.
A requirement a project doesn't publish is written as "Not stated".

`install` tells the in-app installer where the Windows build lives:
    github   - repo + asset regex; the newest release is looked up at install
               time and `pinned_url` is used if that lookup fails
    url      - a fixed official URL
    archive  - zip | tar.gz | 7z | rar (7z/rar are unpacked with Windows' own tar.exe)
    portable - "dir:<name>" or "file:<name>" created next to the exe after unpacking,
               as each project's own docs describe for portable mode
`vetted` ports are long-standing, widely used projects. Unvetted ones are newer
community builds: the UI makes the player confirm before installing them.
"""
from __future__ import annotations

from typing import Any, Optional

VERIFIED_ON = "2026-11-28"
NS = "Not stated"

# --------------------------------------------------------------------------
# Emulators (keyed by manifest runner_type)
# --------------------------------------------------------------------------
EMULATORS: dict[str, dict[str, Any]] = {
    "retroarch": {
        "name": "RetroArch 1.22.2",
        "homepage": "https://www.retroarch.com/",
        "download_page": "https://www.retroarch.com/?page=platforms",
        "exe_name": "retroarch.exe",
        "install": {
            "kind": "url",
            "url": "https://buildbot.libretro.com/stable/1.22.2/windows/x86_64/RetroArch.7z",
            "archive": "7z",
            "folder": "RetroArch",
            "with_cores": True,
        },
        "setup_steps": [
            "Install puts RetroArch in MarioHub's emulators folder and adds the 4 cores MarioHub uses.",
            "Manual: download the 64-bit 7z, extract it to a folder you can write to (not Program Files).",
            "Cores: Online Updater > Core Downloader, or MarioHub's Install core buttons.",
            "Lost Levels (Famicom Disk System) needs disksys.rom dumped from your own hardware in RetroArch's system folder.",
        ],
        "requirements": {"os": "Windows 7 to 11 (64-bit build)", "cpu": NS, "gpu": NS, "ram": NS,
                         "notes": "RetroArch publishes no minimum specs."},
        "requirements_source": "https://www.retroarch.com/?page=platforms",
    },
    "dolphin": {
        "name": "Dolphin 2609b",
        "homepage": "https://dolphin-emu.org/",
        "download_page": "https://dolphin-emu.org/download/",
        "exe_name": "Dolphin.exe",
        "install": {
            "kind": "url",
            "url": "https://dl.dolphin-emu.org/releases/2609b/dolphin-2609b-x64.7z",
            "archive": "7z",
            "folder": "Dolphin",
            "portable": "file:portable.txt",
        },
        "setup_steps": [
            "Install the 64-bit Microsoft Visual C++ redistributable if Windows asks for it.",
            "Install (or extract the Windows x64 7z) and keep portable.txt next to Dolphin.exe for a local User folder.",
            "Use disc dumps of discs you own.",
        ],
        "requirements": {"os": "Windows 10 or newer, 64-bit only",
                         "cpu": "Fast single-core speed; 4+ cores ideal (no hard minimum)",
                         "gpu": "DirectX 11.1 and OpenGL 4.4", "ram": "2 GB or more", "notes": ""},
        "requirements_source": "https://dolphin-emu.org/docs/faq/",
    },
    "cemu": {
        "name": "Cemu 2.6",
        "homepage": "https://cemu.info/",
        "download_page": "https://github.com/cemu-project/Cemu/releases",
        "exe_name": "Cemu.exe",
        "install": {
            "kind": "github", "repo": "cemu-project/Cemu", "asset": r"windows-x64\.zip$",
            "pinned_url": "https://github.com/cemu-project/Cemu/releases/download/v2.6/cemu-2.6-windows-x64.zip",
            "archive": "zip", "folder": "Cemu", "portable": "dir:portable",
        },
        "setup_steps": [
            "Install the Visual C++ 2017 x64 redistributable if Windows asks for it.",
            "Install (or extract the zip). A 'portable' folder next to Cemu.exe keeps settings local.",
            ".wua dumps need no keys; .wud/.wux need keys.txt from your own Wii U.",
        ],
        "requirements": {"os": "Windows 7 x64 or newer", "cpu": NS, "gpu": "OpenGL 4.5 or Vulkan 1.2",
                         "ram": "4 GB minimum, 8 GB+ recommended", "notes": ""},
        "requirements_source": "https://cemu.info/",
    },
    "melonds": {
        "name": "melonDS 1.1",
        "homepage": "https://melonds.kuribo64.net/",
        "download_page": "https://melonds.kuribo64.net/downloads.php",
        "exe_name": "melonDS.exe",
        "install": {
            "kind": "github", "repo": "melonDS-emu/melonDS", "asset": r"windows-x86_64\.zip$",
            "pinned_url": "https://github.com/melonDS-emu/melonDS/releases/download/1.1/melonDS-1.1-windows-x86_64.zip",
            "archive": "zip", "folder": "melonDS",
        },
        "setup_steps": [
            "Install (or extract the zip).",
            "melonDS's FAQ asks for bios9.bin, bios7.bin and firmware.bin dumped from your own DS: Emu Settings > DS-mode.",
            "Use cartridges dumped from your own hardware.",
        ],
        "requirements": {"os": NS, "cpu": NS, "gpu": NS, "ram": NS,
                         "notes": "melonDS publishes no real minimum specs."},
        "requirements_source": "https://melonds.kuribo64.net/faq.php",
    },
    "azahar": {
        "name": "Azahar 2127.0.1",
        "homepage": "https://azahar-emu.org/",
        "download_page": "https://azahar-emu.org/pages/download/",
        "exe_name": "azahar.exe",
        "install": {
            "kind": "github", "repo": "azahar-emu/azahar", "asset": r"^azahar-windows-msvc-[^/]*\d\.zip$",
            "pinned_url": "https://github.com/azahar-emu/azahar/releases/download/2127.0.1/azahar-windows-msvc-2127.0.1.zip",
            "archive": "zip", "folder": "Azahar",
        },
        "setup_steps": [
            "Install (or download the Windows zip/installer; Azahar suggests the MXE build if unsure).",
            "Use cartridges dumped from your own 3DS.",
        ],
        "requirements": {"os": "Windows 10 64-bit (Windows on ARM not supported)",
                         "cpu": "x86-64 with SSE4.2, PassMark single-thread above 1,800",
                         "gpu": "OpenGL 4.3 or Vulkan 1.1", "ram": "2 GB minimum, 4 GB recommended", "notes": ""},
        "requirements_source": "https://github.com/azahar-emu/azahar",
    },
    "ryujinx": {
        "name": "Ryubing 1.3.3 (Ryujinx fork)",
        "homepage": "https://ryujinx.app/",
        "download_page": "https://ryujinx.app/download",
        "exe_name": "Ryujinx.exe",
        "install": {
            "kind": "url",
            "url": "https://git.ryujinx.app/projects/Ryubing/releases/download/1.3.3/ryujinx-1.3.3-win_x64.zip",
            "archive": "zip", "folder": "Ryujinx", "portable": "dir:portable",
        },
        "setup_steps": [
            "Install (or extract the zip). A 'portable' folder next to Ryujinx.exe keeps keys and saves local.",
            "In Ryujinx: Actions > Install Keys, using prod.keys dumped from your own Switch.",
            "Actions > Install Firmware, using firmware dumped from your own Switch.",
            "Last stable release is 1.3.3 (Oct 2025). Eden (eden-emu.dev) also works: pick eden.exe and set its arguments to -f -g {rom}.",
        ],
        "requirements": {"os": "Windows 10 build 19041 or newer", "cpu": "Recommended: Ryzen 5 3600",
                         "gpu": "OpenGL 4.5 or Vulkan 1.2 (recommended: GTX 1060 6GB)",
                         "ram": "8 GB minimum, 16 GB recommended", "notes": ""},
        "requirements_source": "https://git.ryujinx.app/projects/Ryubing/wiki/Setup-&-Configuration-Guide",
    },
}

CORE_BASE = "https://buildbot.libretro.com/nightly/windows/x86_64/latest/"
CORES: dict[str, dict[str, str]] = {
    name: {"url": CORE_BASE + name + ".zip", "docs": f"https://docs.libretro.com/library/{doc}/"}
    for name, doc in (("mesen_libretro.dll", "mesen"), ("snes9x_libretro.dll", "snes9x"),
                      ("gambatte_libretro.dll", "gambatte"), ("mupen64plus_next_libretro.dll", "mupen64plus"))
}


# --------------------------------------------------------------------------
# Native ports / static recomps (keyed by manifest game id)
# Existence and Windows release checked on GitHub 2026-11-28. Every one needs
# a dump of the player's own game; none ships game files.
# --------------------------------------------------------------------------
def _gh(name, repo, asset, *, vetted=False, archive="zip", note="", requirements=None, installable=True,
        exe_hint=None, easy=True, first_run="", launch_args=None, rom_name=None, needs_extracted=False,
        build_tool=None, build_args=None, exe_after=None):
    """One native port.

    easy            runs from its own download with no extra tools (Install everything prefers these)
    first_run       what the player does the first time it starts (shown in the game page)
    launch_args     arguments MarioHub passes ([] = none; most ports pick the game in their own launcher)
    rom_name        MarioHub copies the linked dump next to the exe under this name before launch
    needs_extracted needs the game's extracted folders (Switch ExeFS/RomFS), not the .nsp/.xci MarioHub links
    build_tool      regex of a builder/script in the download; MarioHub runs it with build_args once
    exe_after       regex of the program the builder makes; MarioHub switches to it when it appears
    archive         zip | tar.gz | 7z | rar | file (a single portable .exe) | installer (run the setup .exe)
    """
    return {
        "exe_hint": exe_hint,
        "name": name, "repo": repo,
        "homepage": f"https://github.com/{repo}",
        "download_page": f"https://github.com/{repo}/releases",
        "install": ({"kind": "github", "repo": repo, "asset": asset, "archive": archive} if installable else None),
        "vetted": vetted, "note": note,
        "requirements": requirements,
        "easy": easy, "first_run": first_run,
        "launch_args": launch_args if launch_args is not None else [],
        "rom_name": rom_name, "needs_extracted": needs_extracted,
        "build_tool": build_tool, "build_args": build_args or [], "exe_after": exe_after,
    }


# First-run steps come from each project's README (read 2026-11-28).
PORTS: dict[str, list[dict[str, Any]]] = {
    "smb1": [_gh("Super Mario Bros. NES Recomp", "mstan/SuperMarioBrosNESRecomp", r"windows-x64\.zip$",
                 first_run="First start asks for your Super Mario Bros. (World) .nes. Pick the file MarioHub shows; it's remembered."),
             _gh("SMB-Vanilla (C decomp)", "nukep/SMB-Vanilla", r"win32-x64.*\.zip$", launch_args=["{rom}"],
                 first_run="Nothing to do: MarioHub hands it your .nes.")],
    "smas": [_gh("Super Mario All-Stars PC Port", "Darhkfox/SuperMarioAllStars", r"PC-v.*\.zip$",
                  exe_hint=r"^SuperMarioAllStars\.exe$", rom_name="Super Mario All-Stars (USA).sfc",
                  note="Made for the 1993 USA cartridge (CRC32 925637C7).",
                  first_run="Nothing to do: MarioHub puts your .sfc next to it. Pick a game on its launcher.")],
    "smb_lost_levels": [_gh("SMB2 Japan FDS Recomp", "mstan/SuperMarioBros2JapanFDSRecomp", r"windows-x64\.zip$",
                            note="Needs your own FDS disk image and FDS BIOS dump.",
                            first_run="In its launcher pick your .fds disk image, then Settings > System > Select BIOS... and pick your disksys.rom.")],
    "smb3": [_gh("Mushroom Recompiled", "gorigamia/mushroomrecompiled", r"Windows-x64\.zip$",
                 note="Made for the USA PRG1 cartridge.",
                 first_run="Press Select ROM and pick your .nes. It's remembered.")],
    "smw": [_gh("Super Mario World Recomp", "mstan/SuperMarioWorldRecomp", r"windows-x64.*\.zip$",
                first_run="First start opens a file picker: pick your Super Mario World (USA) .sfc/.smc. It's remembered."),
            _gh("smw (snesrev C port)", "snesrev/smw", r"^smw_.*\.zip$", vetted=True, easy=False,
                rom_name="smw.sfc",
                first_run="Needs a one-time asset step with Python (extract_assets.bat), as its README explains.")],
    "yoshis_island": [_gh("SMW2 Recomp", "mpolizel/SMW2Recomp", r"windows-x64\.zip$",
                          note="Builds locally on first run.", exe_hint=r"YoshisIsland",
                          first_run="Pick your Yoshi's Island (USA) .sfc when asked. It builds once (a few minutes), then plays.")],
    "sml": [_gh("Super Mario Land Recomp", "omegakatana92/Super-Mario-Land-Recomp", r"^Super\.Mario\.Land\.\d.*\.zip$",
                first_run="If it asks for a ROM, pick your Super Mario Land .gb.")],
    "sml2": [_gh("Six Golden Coins (sml2-rs)", "patricksmill/sml2-rs", r"windows-x64\.zip$",
                 first_run="Settings > Game > Import ROM... and pick your .gb. It restarts by itself.")],
    "sm64": [_gh("sm64coopdx", "coop-deluxe/sm64coopdx", r"Windows\.zip$", vetted=True,
                 note="Needs a US .z64 dump of your own cartridge.", exe_hint=r"^sm64coopdx\.exe$",
                 first_run="First start asks for your US .z64. Pick the file MarioHub shows.")],
    "sms": [_gh("SMS Launcher (Sunshine PC port)", "chasem-dev/sms-launcher", r"win-portable\.exe$", archive="file",
                note="Made for GMSE01 rev 0.",
                first_run="In the launcher: Download setup files, then Choose disc image and pick your GMSE01 disc. It builds once.")],
    "nsmb_ds": [_gh("NSMB DS VanillaPlus", "xcoffeetommyx/NSMB-DS-VanillaPlus-Releases", r"Builder\.zip$",
                    note="Needs a clean USA ROM.", exe_hint=r"Builder", exe_after=r"^Play-VanillaPlus",
                    first_run="The builder opens: browse for your .nds, press Build, then Play. After that MarioHub starts the built game directly.")],
    "sm64ds": [_gh("Super Mario 64 DS Recomp", "mstan/supermario64dsrecomp", r"windows-x64.*\.zip$",
                   note="Made for the EU cartridge.", rom_name="Super Mario 64 DS.nds",
                   first_run="Nothing to do: MarioHub puts your .nds next to it.")],
    "sm3dl": [_gh("Super Mario 3D Land Recompiled", "Okxmir/super-mario-3d-land-recompiled",
                  r"Windows-x64.*\.rar$", archive="rar", note="Made for the EU cartridge (decrypted).",
                  build_tool=r"^build\.cmd$", build_args=["-Portable", "-Cartridge", "{rom}", "-Language", "en"],
                  exe_after=r"^SuperMario3DLandRecompiled\.exe$",
                  first_run="MarioHub runs its build with your .3ds once (it downloads its own tools, takes a while), then plays.")],
    "nsmb_wii": [_gh("NSMBWiicompiled", "ral1009/NSMBWiicompiled", r"\.zip$",
                     note="Made for PAL SMNP01 and USA SMNE01 rev 1.", exe_hint=r"^NSMBWCompiled\.exe$",
                     first_run="The setup window asks for your disc image once, then Play."),
                 _gh("NSMB Wii Recompilation", "WitherBlitz/NSMB-Wii-Recompilation", r"windows-x64\.zip$",
                     easy=False, exe_hint=r"^NSMBW\.exe$",
                     first_run="Needs the game extracted with Dolphin (Extract Entire Disc); first start asks for that folder.")],
    "smg": [_gh("Nebula", "keepvaibin/nebula", r"Setup\.exe$", archive="installer",
                note="Comes as a setup program (it can also install as a portable copy).",
                first_run="MarioHub opens Nebula's setup: choose your disc image and Install, then Browse... to Nebula.exe.")],
    "nsmbu": [_gh("NSMBU Recomp", "nsmbu-recomp/nsmbu-recomp", r"windows-x86_64\.zip$",
                  note="Vulkan; needs your own dump.", exe_hint=r"^NSMBU\.exe$",
                  first_run="First start opens its installer: pick your .wua, or .wud/.wux plus keys. Takes a few minutes once.")],
    "smo": [_gh("Super Odyssey PC Recomp", "Simon3Sarkis/super-odyssey-pc-recomp", r"windows\.zip$", needs_extracted=True,
                first_run="Choose the folder with the exefs and romfs of your own game (1.0.0, or 1.4.1 with the update applied)."),
            _gh("OdysseyRecomp", "rwwo8/OdysseyRecomp", r"windows\.zip$", needs_extracted=True,
                first_run="Choose the folder with the exefs and romfs of your own game (1.0.0, no updates).")],
    "smb_wonder": [_gh("SuperWonders", "vfjoo888/SuperWonders", r"Windows-x64\.zip$", needs_extracted=True, easy=False,
                       requirements={"os": "Windows 10/11 64-bit", "cpu": "AVX2 support", "gpu": "Vulkan 1.3",
                                     "ram": "16 GB", "notes": "Marked provisional in the project's README."},
                       first_run="Run Start WonderBuilder.cmd, pick your ExeFS and RomFS folders and an output folder, Build, then Browse... to wonder.exe.")],
    "sm3dw_bf": [_gh("Super3D", "vfjoo888/Super3D", r"Windows-x64\.zip$", needs_extracted=True,
                     first_run="Its launcher prepares the game from your ExeFS and RomFS folders.")],
}
# no playable native port found as of VERIFIED_ON: smb2_usa, smg2, sm3dw (Wii U), smas_smw, nslu, nsmbud, sm3das

# Program names each port's README gives, used by "Already have tools?" folder scans:
# game id -> [(port index, regex on the file name)]
PORT_EXES: dict[str, list[tuple[int, str]]] = {
    "smb1": [(0, r"^SuperMarioBrosRecomp\.exe$"), (1, r"^smbvanilla\.exe$")],
    "smb_lost_levels": [(0, r"^SuperMarioBros2JapanFDSRecomp\.exe$")],
    "smb3": [(0, r"^MushroomRecompiled\.exe$")],
    "smw": [(0, r"^SuperMarioWorldSNESRecomp\.exe$"), (1, r"^smw\.exe$")],
    "yoshis_island": [(0, r"^SuperMarioWorld2YoshisIsland.*\.exe$")],
    "sml2": [(0, r"^sml2\.exe$")],
    "sm64": [(0, r"^sm64coopdx\.exe$")],
    "sms": [(0, r"^SMS[- ]Launcher.*\.exe$")],
    "nsmb_ds": [(0, r"^Play-VanillaPlus\.exe$")],
    "sm64ds": [(0, r"^SuperMario64DSRecomp\.exe$")],
    "sm3dl": [(0, r"^SuperMario3DLandRecompiled\.exe$")],
    "nsmb_wii": [(0, r"^NSMBWCompiled\.exe$"), (1, r"^NSMBW\.exe$")],
    "smg": [(0, r"^Nebula\.exe$")],
    "nsmbu": [(0, r"^NSMBU\.exe$")],
    "smo": [(0, r"^SuperOdysseyRecomp\.exe$"), (1, r"^OdysseyRecomp\.exe$")],
    "smb_wonder": [(0, r"^wonder\.exe$")],
    "smas": [(0, r"^SuperMarioAllStars\.exe$")],
}

ALLOWED_HOSTS = (
    "github.com", "api.github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com",
    "buildbot.libretro.com", "dl.dolphin-emu.org", "git.ryujinx.app",
    "aka.ms", "download.visualstudio.microsoft.com",
)
NEEDS_VCREDIST = {"dolphin", "cemu", "azahar"}


def emulator(rt: str) -> Optional[dict[str, Any]]:
    return EMULATORS.get(rt)


def best_port(game_id: str, allow_unvetted: bool = True) -> Optional[int]:
    """The port Install everything picks: one-click, runs on its own, vetted first."""
    cands = [(i, p) for i, p in enumerate(ports(game_id)) if p["install"] and p["easy"]
             and p["install"]["archive"] != "installer" and (allow_unvetted or p["vetted"])]
    if not cands:
        return None
    cands.sort(key=lambda ip: (not ip[1]["vetted"], ip[0]))
    return cands[0][0]


def ports(game_id: str) -> list[dict[str, Any]]:
    return PORTS.get(game_id, [])


def public_emulator(rt: str) -> dict[str, Any]:
    e = EMULATORS.get(rt)
    if not e:
        return {}
    return {k: e[k] for k in ("name", "homepage", "download_page", "exe_name", "setup_steps",
                              "requirements", "requirements_source")} | {"installable": bool(e.get("install")),
                                                                         "verified_on": VERIFIED_ON}


def public_ports(game_id: str) -> list[dict[str, Any]]:
    return [{"index": i, "name": p["name"], "repo": p["repo"], "homepage": p["homepage"],
             "download_page": p["download_page"], "installable": bool(p["install"]), "vetted": p["vetted"],
             "note": p["note"], "requirements": p["requirements"], "verified_on": VERIFIED_ON,
             "easy": p["easy"], "first_run": p["first_run"], "needs_extracted": p["needs_extracted"],
             "archive": (p["install"] or {}).get("archive", "")}
            for i, p in enumerate(ports(game_id))]


def known_urls() -> set[str]:
    """Every page the UI may open in the browser (open_url refuses anything else)."""
    out: set[str] = set()
    for e in EMULATORS.values():
        out |= {e["homepage"], e["download_page"], e["requirements_source"]}
    for c in CORES.values():
        out.add(c["docs"])
    for lst in PORTS.values():
        for p in lst:
            out |= {p["homepage"], p["download_page"]}
    return out
