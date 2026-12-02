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
community builds: the UI makes the player confirm before installing them, shows
the repo's age and stars first, and Install everything leaves them out unless
the player opts in.

Every native port is PINNED to one reviewed release (PORT_PINS): the installer
downloads exactly that file and refuses it unless its SHA-256 matches. A newer
release is only used after its hash is added here (tools/update_pins.py).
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
            "Install puts RetroArch in CoinBlock Launcher's emulators folder and adds the 4 cores CoinBlock Launcher uses.",
            "Manual: download the 64-bit 7z, extract it to a folder you can write to (not Program Files).",
            "Cores: Online Updater > Core Downloader, or CoinBlock Launcher's Install core buttons.",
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
# Pinned releases: repo -> (tag, asset file name, sha256 of that file).
# Hashes are GitHub's own asset digests (or computed from the download where
# GitHub shows none), read 2026-11-29. Regenerate with tools/update_pins.py.
# --------------------------------------------------------------------------
PORT_PINS: dict[str, tuple[str, str, str]] = {
    "mstan/SuperMarioBrosNESRecomp": ("v1.12.14", "SuperMarioBrosRecomp-windows-x64.zip",
                                      "a6b09f81bf8add1769f095b340b3172a8209b0cdf3b23d93ad43ed40221f57aa"),
    "nukep/SMB-Vanilla": ("v0.1.0", "smb-vanilla-win32-x64_0.1.0.zip",
                          "4e551fc94a4cd63f76bd2433c6220105a8708a0641fc534d003000512f046dec"),
    "Darhkfox/SuperMarioAllStars": ("v1.1.1", "SuperMarioAllStars-PC-v1.1.1.zip",
                                    "774a0fa08d0c697e83ed09b3e563a707edc1feb9f3a085a492216a87bd4d8445"),
    "mstan/SuperMarioBros2JapanFDSRecomp": ("v0.0.3", "SuperMarioBros2JapanFDSRecomp-Japan-FDS-v0.0.3-windows-x64.zip",
                                            "a12a60d2f806be09b475338ab99e5ef692032c8207f64f1de7b4efffed214a6d"),
    "gorigamia/mushroomrecompiled": ("v1.6.0", "MushroomRecompiled-v1.6.0-Windows-x64.zip",
                                     "abd337bd9590bc0084c58045441738c89c44c26cb4d9a14a2b2a678d6d361bc8"),
    "mstan/SuperMarioWorldRecomp": ("v0.15.14", "SuperMarioWorldRecomp-windows-x64-v0.15.14.zip",
                                    "88f52a2d7e0328784a070b052e3cc403bdcb12bbdc92411ff38d62d16c316866"),
    "snesrev/smw": ("v0.1", "smw_0.1.zip",
                    "f2086306d1e93617569ffca4fe010d43578ab41625dab456c3d63b2492b30db3"),
    "mpolizel/SMW2Recomp": ("v0.2.1", "yoshisisland-0.2.1-windows-x64.zip",
                            "4b0ebaf1bb3b61953d751ae68af0aadea48f2f24e60f03cf56778b1cd0109df4"),
    "omegakatana92/Super-Mario-Land-Recomp": ("recomp", "Super.Mario.Land.1.2.zip",
                                              "ab3c651ee958407881997f10b140c7ad7f70122cb0c100058ba567b0eac8040e"),
    "patricksmill/sml2-rs": ("v0.3.1", "SixGoldenCoins-v0.3.1-windows-x64.zip",
                             "a8aa470cb11f2db4039f85d8275e775d263db70ef00d68a689093308c72ebb7b"),
    "coop-deluxe/sm64coopdx": ("v1.5.1", "sm64coopdx_Windows.zip",
                               "2a98c40acb2a46d30cde89f3072c039b641dbdf977985f9e82a040615f1b2381"),
    "chasem-dev/sms-launcher": ("v1.2.0", "SMS-Launcher-1.2.0-win-portable.exe",
                                "7111a34b867c7a261b8be71f076690b51d26d062d2cc76170f9b40ce7c232cea"),
    "xcoffeetommyx/NSMB-DS-VanillaPlus-Releases": ("native-v1.7", "NSMB-VanillaPlus-Offline-Builder.zip",
                                                   "5802f279e8aa4a9b3fdfe50df3ee147db1ede05dcdfd22a66697c23488b589d0"),
    "mstan/supermario64dsrecomp": ("v0.0.4", "SuperMario64DSRecomp-windows-x64-v0.0.4.zip",
                                   "4f8aef2e3e94b18a7117420d701d6dead1379a1842be5297115a18686bb4d99a"),
    "Okxmir/super-mario-3d-land-recompiled": ("v1.1.10", "Super-Mario-3D-Land-Windows-x64-v1.1.10.rar",
                                              "29d1f3396eabe1f2cc3ee80c62eb2eab762edc5704de4498e6fb0f3a94ecec70"),
    "ral1009/NSMBWiicompiled": ("v0.3.0", "NSMBWCompiled-v0.3.0-8e0dab2.zip",
                                "0a8228cff49085c7496900fabc70a43b6e59d9985629d125c021ac0b46120c58"),
    "WitherBlitz/NSMB-Wii-Recompilation": ("v0.5.0", "NSMBW-0.5.0-windows-x64.zip",
                                           "671204f87cc4dd5a9d35e984bb11950610db65f362108fb6e78b2b3fe692f00d"),
    "keepvaibin/nebula": ("v2.0.0-beta.1", "Nebula-Beta-Setup.exe",
                          "7df9db8a0e18726e4a9d6533b5685eae37e4e29bda9e7fc0ee05b62081afab13"),
    "nsmbu-recomp/nsmbu-recomp": ("v0.12.0", "NSMBU-v0.12.0-windows-x86_64.zip",
                                  "1ec5d8a0554f4eb766473ecf827005bef76b3e90606af52ccf20e0fffb0a39f9"),
    "Simon3Sarkis/super-odyssey-pc-recomp": ("v1.0.8", "Super.Odyssey.PC.Recomp-1.0.8-windows.zip",
                                             "514468bf33e102d1dd3c9667f8c4881383d211eec38bca45dddd15a49855537c"),
    "rwwo8/OdysseyRecomp": ("0.2.9", "Odyssey.Recomp-0.2.9-windows.zip",
                            "1017d57231b24a13f24b76e9744a740c757bc7254698d1598b6fcbdbb0bb7f30"),
    "vfjoo888/SuperWonders": ("v0.9.2", "SuperWonders-v0.9.2-Windows-x64.zip",
                              "577883e66af81a17a3970ec0e688454dd00c1f301c1a8a66d8171c90400a0688"),
    "vfjoo888/Super3D": ("v0.3.0", "Super3D-v0.3.0-Windows-x64.zip",
                         "8fd0128cbf791f90d346a7934d7122f878f0fcb093d7c6fc2ff19180ef97f268"),
    # read 2026-11-30 (GitHub asset digests, re-checked against the downloads)
    "HarbourMasters/PaperBoat": ("1.0.3", "Paperboat-Mulberry-Delta-Win64.zip",
                                 "ad7a825befbbad2d925f511fc97cfa26027f825935b413040b9d294d953983f3"),
    "LLCOOLT/paper-cut": ("v0.6.0", "papercut-0.6.0-windows-x64.zip",
                          "842242cb35079a82fd173aab958bc36cf2e91c1aeff904e4c355c8ad6e2b98d5"),
}


def _pin_fields(repo: str) -> dict[str, str]:
    pin = PORT_PINS.get(repo)
    if not pin:
        return {}
    tag, name, sha = pin
    return {"tag": tag, "asset_name": name, "sha256": sha.lower()}


# --------------------------------------------------------------------------
# Native ports / static recomps (keyed by manifest game id)
# Existence and Windows release checked on GitHub 2026-11-28. Every one needs
# a dump of the player's own game; none ships game files.
# --------------------------------------------------------------------------
def _gh(name, repo, asset, *, vetted=False, archive="zip", note="", requirements=None, installable=True,
        exe_hint=None, easy=True, first_run="", launch_args=None, rom_name=None, needs_extracted=False,
        build_tool=None, build_args=None, exe_after=None, regions=None):
    """One native port.

    easy            runs from its own download with no extra tools (Install everything prefers these)
    first_run       what the player does the first time it starts (shown in the game page)
    launch_args     arguments CoinBlock Launcher passes ([] = none; most ports pick the game in their own launcher)
    rom_name        CoinBlock Launcher copies the linked dump next to the exe under this name before launch
                    (without one, a port that picks the game itself still gets the dump next to it under
                    its own file name, and its path on the clipboard: see rom_pick)
    needs_extracted needs the game's extracted folders (Switch ExeFS/RomFS), not the .nsp/.xci CoinBlock Launcher links
    build_tool      regex of a builder/script in the download; CoinBlock Launcher runs it with build_args once
    exe_after       regex of the program the builder makes; CoinBlock Launcher switches to it when it appears
    archive         zip | tar.gz | 7z | rar | file (a single portable .exe) | installer (run the setup .exe)
    regions         the dump regions the port is made for (USA, Europe, Japan, World), from its README;
                    None = the project doesn't say. Shown in the app and checked against the linked file.
    """
    return {
        "exe_hint": exe_hint,
        "name": name, "repo": repo,
        "homepage": f"https://github.com/{repo}",
        "download_page": f"https://github.com/{repo}/releases",
        "install": ({"kind": "github", "repo": repo, "asset": asset, "archive": archive,
                     **_pin_fields(repo)} if installable else None),
        "vetted": vetted, "note": note,
        "requirements": requirements,
        "easy": easy, "first_run": first_run,
        "launch_args": launch_args if launch_args is not None else [],
        "rom_name": rom_name, "needs_extracted": needs_extracted,
        "build_tool": build_tool, "build_args": build_args or [], "exe_after": exe_after,
        "regions": list(regions) if regions else None,
        # the port finds the game itself only through its own picker / launcher: CoinBlock Launcher puts the
        # dump next to the exe (where that picker opens) and copies its path for pasting
        "rom_pick": not rom_name and not needs_extracted and launch_args is None and not build_tool,
    }


# First-run steps come from each project's README (read 2026-11-28).
PORTS: dict[str, list[dict[str, Any]]] = {
    "smb1": [_gh("Super Mario Bros. NES Recomp", "mstan/SuperMarioBrosNESRecomp", r"windows-x64\.zip$", regions=['World'],
                 first_run="First start asks for your Super Mario Bros. (World) .nes. Pick the file CoinBlock Launcher shows; it's remembered."),
             _gh("SMB-Vanilla (C decomp)", "nukep/SMB-Vanilla", r"win32-x64.*\.zip$", launch_args=["{rom}"],
                 first_run="Nothing to do: CoinBlock Launcher hands it your .nes.")],
    "smas": [_gh("Super Mario All-Stars PC Port", "Darhkfox/SuperMarioAllStars", r"PC-v.*\.zip$", regions=['USA'],
                  exe_hint=r"^SuperMarioAllStars\.exe$", rom_name="Super Mario All-Stars (USA).sfc",
                  note="Made for the 1993 USA cartridge (CRC32 925637C7).",
                  first_run="Nothing to do: CoinBlock Launcher puts your .sfc next to it. Pick a game on its launcher.")],
    "smb_lost_levels": [_gh("SMB2 Japan FDS Recomp", "mstan/SuperMarioBros2JapanFDSRecomp", r"windows-x64\.zip$", regions=['Japan'],
                            note="Needs your own FDS disk image and FDS BIOS dump.",
                            first_run="In its launcher pick your .fds disk image, then Settings > System > Select BIOS... and pick your disksys.rom.")],
    "smb3": [_gh("Mushroom Recompiled", "gorigamia/mushroomrecompiled", r"Windows-x64\.zip$", regions=['USA'],
                 note="Made for the USA PRG1 cartridge.",
                 first_run="Press Select ROM and pick your .nes. It's remembered.")],
    "smw": [_gh("Super Mario World Recomp", "mstan/SuperMarioWorldRecomp", r"windows-x64.*\.zip$", regions=['USA'],
                first_run="First start opens a file picker: pick your Super Mario World (USA) .sfc/.smc. It's remembered."),
            _gh("smw (snesrev C port)", "snesrev/smw", r"^smw_.*\.zip$", regions=['USA'], vetted=True, easy=False,
                rom_name="smw.sfc",
                first_run="Needs a one-time asset step with Python (extract_assets.bat), as its README explains.")],
    "yoshis_island": [_gh("SMW2 Recomp", "mpolizel/SMW2Recomp", r"windows-x64\.zip$", regions=['USA'],
                          note="Builds locally on first run.", exe_hint=r"YoshisIsland",
                          first_run="Pick your Yoshi's Island (USA) .sfc when asked. It builds once (a few minutes), then plays.")],
    "sml": [_gh("Super Mario Land Recomp", "omegakatana92/Super-Mario-Land-Recomp", r"^Super\.Mario\.Land\.\d.*\.zip$",
                first_run="If it asks for a ROM, pick your Super Mario Land .gb.")],
    "sml2": [_gh("Six Golden Coins (sml2-rs)", "patricksmill/sml2-rs", r"windows-x64\.zip$",
                 first_run="Settings > Game > Import ROM... and pick your .gb. It restarts by itself.")],
    "sm64": [_gh("sm64coopdx", "coop-deluxe/sm64coopdx", r"Windows\.zip$", regions=['USA'], vetted=True,
                 note="Needs a US .z64 dump of your own cartridge.", exe_hint=r"^sm64coopdx\.exe$",
                 first_run="First start asks for your US .z64. Pick the file CoinBlock Launcher shows.")],
    "sms": [_gh("SMS Launcher (Sunshine PC port)", "chasem-dev/sms-launcher", r"win-portable\.exe$", regions=['USA'], archive="file",
                note="Made for GMSE01 rev 0.",
                first_run="In the launcher: Download setup files, then Choose disc image and pick your GMSE01 disc. It builds once.")],
    "nsmb_ds": [_gh("NSMB DS VanillaPlus", "xcoffeetommyx/NSMB-DS-VanillaPlus-Releases", r"Builder\.zip$", regions=['USA'],
                    note="Needs a clean USA ROM.", exe_hint=r"Builder", exe_after=r"^Play-VanillaPlus",
                    first_run="The builder opens: browse for your .nds, press Build, then Play. After that CoinBlock Launcher starts the built game directly.")],
    "sm64ds": [_gh("Super Mario 64 DS Recomp", "mstan/supermario64dsrecomp", r"windows-x64.*\.zip$", regions=['Europe'],
                   note="Made for the EU cartridge.", rom_name="Super Mario 64 DS.nds",
                   first_run="Nothing to do: CoinBlock Launcher puts your .nds next to it.")],
    "sm3dl": [_gh("Super Mario 3D Land Recompiled", "Okxmir/super-mario-3d-land-recompiled",
                  r"Windows-x64.*\.rar$", regions=['Europe'], archive="rar", note="Made for the EU cartridge (decrypted).",
                  build_tool=r"^build\.cmd$", build_args=["-Portable", "-Cartridge", "{rom}", "-Language", "en"],
                  exe_after=r"^SuperMario3DLandRecompiled\.exe$",
                  first_run="CoinBlock Launcher runs its build with your .3ds once (it downloads its own tools, takes a while), then plays.")],
    "nsmb_wii": [_gh("NSMBWiicompiled", "ral1009/NSMBWiicompiled", r"\.zip$", regions=['USA', 'Europe'],
                     note="Made for PAL SMNP01 and USA SMNE01 rev 1.", exe_hint=r"^NSMBWCompiled\.exe$",
                     first_run="The setup window asks for your disc image once, then Play."),
                 _gh("NSMB Wii Recompilation", "WitherBlitz/NSMB-Wii-Recompilation", r"windows-x64\.zip$",
                     easy=False, exe_hint=r"^NSMBW\.exe$",
                     first_run="Needs the game extracted with Dolphin (Extract Entire Disc); first start asks for that folder.")],
    "smg": [_gh("Nebula", "keepvaibin/nebula", r"Setup\.exe$", archive="installer",
                note="Comes as a setup program (it can also install as a portable copy).",
                first_run="CoinBlock Launcher opens Nebula's setup: choose your disc image and Install, then Browse... to Nebula.exe.")],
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
    # ---- Paper Mario (checked on GitHub 2026-11-30)
    "paper_mario": [_gh("PaperBoat (Harbour Masters)", "HarbourMasters/PaperBoat", r"Win64\.zip$", regions=['USA'], vetted=True,
                        note="Needs the US .z64 of your own cartridge (SHA-1 3837f44c...).",
                        exe_hint=r"^Paperboat\.exe$",
                        first_run="First start asks for your US .z64. Pick the file CoinBlock Launcher shows; it extracts the assets once.")],
    "ttyd": [_gh("Paper Cut", "LLCOOLT/paper-cut", r"windows-x64\.zip$", regions=['Japan', 'USA', 'Europe'],
                 note="Plays the JP (G8MJ01), US (G8ME01) and EU (G8MP01) discs (.iso, .gcm or .rvz).",
                 exe_hint=r"^Paper Cut\.exe$",
                 first_run="Add your disc image to its library (Add game), pick it and play.")],
}
# no playable native port found as of VERIFIED_ON: smb2_usa, smg2, sm3dw (Wii U), smas_smw, nslu, nsmbud, sm3das,
# super_paper_mario, sticker_star, color_splash, origami_king, ttyd_nx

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
    "paper_mario": [(0, r"^Paperboat\.exe$")],
    "ttyd": [(0, r"^Paper Cut\.exe$")],
}

ALLOWED_HOSTS = (
    "github.com", "api.github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com",
    "buildbot.libretro.com", "dl.dolphin-emu.org", "git.ryujinx.app",
    "aka.ms", "download.visualstudio.microsoft.com",
)
NEEDS_VCREDIST = {"dolphin", "cemu", "azahar"}


def emulator(rt: str) -> Optional[dict[str, Any]]:
    return EMULATORS.get(rt)


def best_port(game_id: str, allow_unvetted: bool = False) -> Optional[int]:
    """The port Install everything picks: one-click, runs on its own, vetted first.

    Unreviewed ports are only considered when the player opted in (allow_unvetted)."""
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
             "archive": (p["install"] or {}).get("archive", ""),
             "pinned_tag": (p["install"] or {}).get("tag", ""),
             "regions": p.get("regions"), "rom_pick": p.get("rom_pick", False)}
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
