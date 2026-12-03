/* Dev-only fake backend so the UI can be previewed in a normal browser:
 *   cd CoinBlock Launcher && python -m http.server 8000
 *   open http://localhost:8000/ui/index.html?mock=1
 * It reads the real manifest and fakes a few linked games plus the
 * Emulators & Ports state (nothing set at first, so the welcome wizard shows).
 * "Browse…" pretends the player picked a file. Nothing here is used by CoinBlockLauncher.exe.
 */
(function () {
  const ERAS = { "2d_classics": "2D Classics", "n64_gc": "N64 & GC", "ds_3ds": "DS & 3DS", "wii_wiiu": "Wii & Wii U", "switch": "Switch" };
  const SERIES = { mario: "Super Mario", paper_mario: "Paper Mario" };
  const CATALOG = {
    retroarch: { label: "RetroArch", exe: "retroarch.exe", hint: "Pick retroarch.exe in your RetroArch folder. Cores in its cores\\ folder are found automatically." },
    dolphin: { label: "Dolphin", exe: "Dolphin.exe", hint: "Pick Dolphin.exe." },
    cemu: { label: "Cemu", exe: "Cemu.exe", hint: "Pick Cemu.exe." },
    melonds: { label: "melonDS", exe: "melonDS.exe", hint: "Pick melonDS.exe." },
    azahar: { label: "Azahar (3DS, Citra family)", exe: "azahar.exe", hint: "Pick azahar.exe (older Citra-family builds: citra-qt.exe)." },
    ryujinx: { label: "Switch emulator (Ryujinx family)", exe: "Ryujinx.exe", hint: "Pick Ryujinx.exe. Another Switch emulator works too: pick its exe and adjust its launch arguments under Advanced." },
  };
  const CORE_LABELS = { "mesen_libretro.dll": "Mesen core", "snes9x_libretro.dll": "Snes9x core", "gambatte_libretro.dll": "Gambatte core", "mupen64plus_next_libretro.dll": "Mupen64Plus-Next core" };
  // generated from coinblock/catalog.py (dev preview only)
  const OFFICIAL = {"emu": {"retroarch": {"name": "RetroArch 1.22.2", "homepage": "https://www.retroarch.com/", "download_page": "https://www.retroarch.com/?page=platforms", "exe_name": "retroarch.exe", "setup_steps": ["Install puts RetroArch in CoinBlock Launcher's emulators folder and adds the 4 cores CoinBlock Launcher uses.", "Manual: download the 64-bit 7z, extract it to a folder you can write to (not Program Files).", "Cores: Online Updater > Core Downloader, or CoinBlock Launcher's Install core buttons.", "Lost Levels (Famicom Disk System) needs disksys.rom dumped from your own hardware in RetroArch's system folder."], "requirements": {"os": "Windows 7 to 11 (64-bit build)", "cpu": "Not stated", "gpu": "Not stated", "ram": "Not stated", "notes": "RetroArch publishes no minimum specs."}, "requirements_source": "https://www.retroarch.com/?page=platforms", "installable": true, "verified_on": "2026-11-28"}, "dolphin": {"name": "Dolphin 2609b", "homepage": "https://dolphin-emu.org/", "download_page": "https://dolphin-emu.org/download/", "exe_name": "Dolphin.exe", "setup_steps": ["Install the 64-bit Microsoft Visual C++ redistributable if Windows asks for it.", "Install (or extract the Windows x64 7z) and keep portable.txt next to Dolphin.exe for a local User folder.", "Use disc dumps of discs you own."], "requirements": {"os": "Windows 10 or newer, 64-bit only", "cpu": "Fast single-core speed; 4+ cores ideal (no hard minimum)", "gpu": "DirectX 11.1 and OpenGL 4.4", "ram": "2 GB or more", "notes": ""}, "requirements_source": "https://dolphin-emu.org/docs/faq/", "installable": true, "verified_on": "2026-11-28"}, "cemu": {"name": "Cemu 2.6", "homepage": "https://cemu.info/", "download_page": "https://github.com/cemu-project/Cemu/releases", "exe_name": "Cemu.exe", "setup_steps": ["Install the Visual C++ 2017 x64 redistributable if Windows asks for it.", "Install (or extract the zip). A 'portable' folder next to Cemu.exe keeps settings local.", ".wua dumps need no keys; .wud/.wux need keys.txt from your own Wii U."], "requirements": {"os": "Windows 7 x64 or newer", "cpu": "Not stated", "gpu": "OpenGL 4.5 or Vulkan 1.2", "ram": "4 GB minimum, 8 GB+ recommended", "notes": ""}, "requirements_source": "https://cemu.info/", "installable": true, "verified_on": "2026-11-28"}, "melonds": {"name": "melonDS 1.1", "homepage": "https://melonds.kuribo64.net/", "download_page": "https://melonds.kuribo64.net/downloads.php", "exe_name": "melonDS.exe", "setup_steps": ["Install (or extract the zip).", "melonDS's FAQ asks for bios9.bin, bios7.bin and firmware.bin dumped from your own DS: Emu Settings > DS-mode.", "Use cartridges dumped from your own hardware."], "requirements": {"os": "Not stated", "cpu": "Not stated", "gpu": "Not stated", "ram": "Not stated", "notes": "melonDS publishes no real minimum specs."}, "requirements_source": "https://melonds.kuribo64.net/faq.php", "installable": true, "verified_on": "2026-11-28"}, "azahar": {"name": "Azahar 2127.0.1", "homepage": "https://azahar-emu.org/", "download_page": "https://azahar-emu.org/pages/download/", "exe_name": "azahar.exe", "setup_steps": ["Install (or download the Windows zip/installer; Azahar suggests the MXE build if unsure).", "Use cartridges dumped from your own 3DS."], "requirements": {"os": "Windows 10 64-bit (Windows on ARM not supported)", "cpu": "x86-64 with SSE4.2, PassMark single-thread above 1,800", "gpu": "OpenGL 4.3 or Vulkan 1.1", "ram": "2 GB minimum, 4 GB recommended", "notes": ""}, "requirements_source": "https://github.com/azahar-emu/azahar", "installable": true, "verified_on": "2026-11-28"}, "ryujinx": {"name": "Ryubing 1.3.3 (Ryujinx fork)", "homepage": "https://ryujinx.app/", "download_page": "https://ryujinx.app/download", "exe_name": "Ryujinx.exe", "setup_steps": ["Install (or extract the zip). A 'portable' folder next to Ryujinx.exe keeps keys and saves local.", "In Ryujinx: Actions > Install Keys, using prod.keys dumped from your own Switch.", "Actions > Install Firmware, using firmware dumped from your own Switch.", "Last stable release is 1.3.3 (Oct 2025). Eden (eden-emu.dev) also works: pick eden.exe and set its arguments to -f -g {rom}."], "requirements": {"os": "Windows 10 build 19041 or newer", "cpu": "Recommended: Ryzen 5 3600", "gpu": "OpenGL 4.5 or Vulkan 1.2 (recommended: GTX 1060 6GB)", "ram": "8 GB minimum, 16 GB recommended", "notes": ""}, "requirements_source": "https://git.ryujinx.app/projects/Ryubing/wiki/Setup-&-Configuration-Guide", "installable": true, "verified_on": "2026-11-28"}}, "ports": {"smb1": [{"index": 0, "name": "Super Mario Bros. NES Recomp", "repo": "mstan/SuperMarioBrosNESRecomp", "homepage": "https://github.com/mstan/SuperMarioBrosNESRecomp", "download_page": "https://github.com/mstan/SuperMarioBrosNESRecomp/releases", "installable": true, "vetted": false, "note": "", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "First start asks for your Super Mario Bros. (World) .nes. Pick the file CoinBlock Launcher shows; it's remembered.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v1.12.14", "regions": ["World"], "rom_pick": true}, {"index": 1, "name": "SMB-Vanilla (C decomp)", "repo": "nukep/SMB-Vanilla", "homepage": "https://github.com/nukep/SMB-Vanilla", "download_page": "https://github.com/nukep/SMB-Vanilla/releases", "installable": true, "vetted": false, "note": "", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "Nothing to do: CoinBlock Launcher hands it your .nes.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v0.1.0", "regions": null, "rom_pick": false}], "smas": [{"index": 0, "name": "Super Mario All-Stars PC Port", "repo": "Darhkfox/SuperMarioAllStars", "homepage": "https://github.com/Darhkfox/SuperMarioAllStars", "download_page": "https://github.com/Darhkfox/SuperMarioAllStars/releases", "installable": true, "vetted": false, "note": "Made for the 1993 USA cartridge (CRC32 925637C7).", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "Nothing to do: CoinBlock Launcher puts your .sfc next to it. Pick a game on its launcher.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v1.1.1", "regions": ["USA"], "rom_pick": false}], "smb_lost_levels": [{"index": 0, "name": "SMB2 Japan FDS Recomp", "repo": "mstan/SuperMarioBros2JapanFDSRecomp", "homepage": "https://github.com/mstan/SuperMarioBros2JapanFDSRecomp", "download_page": "https://github.com/mstan/SuperMarioBros2JapanFDSRecomp/releases", "installable": true, "vetted": false, "note": "Needs your own FDS disk image and FDS BIOS dump.", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "In its launcher pick your .fds disk image, then Settings > System > Select BIOS... and pick your disksys.rom.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v0.0.3", "regions": ["Japan"], "rom_pick": true}], "smb3": [{"index": 0, "name": "Mushroom Recompiled", "repo": "gorigamia/mushroomrecompiled", "homepage": "https://github.com/gorigamia/mushroomrecompiled", "download_page": "https://github.com/gorigamia/mushroomrecompiled/releases", "installable": true, "vetted": false, "note": "Made for the USA PRG1 cartridge.", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "Press Select ROM and pick your .nes. It's remembered.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v1.6.0", "regions": ["USA"], "rom_pick": true}], "smw": [{"index": 0, "name": "Super Mario World Recomp", "repo": "mstan/SuperMarioWorldRecomp", "homepage": "https://github.com/mstan/SuperMarioWorldRecomp", "download_page": "https://github.com/mstan/SuperMarioWorldRecomp/releases", "installable": true, "vetted": false, "note": "", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "First start opens a file picker: pick your Super Mario World (USA) .sfc/.smc. It's remembered.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v0.15.14", "regions": ["USA"], "rom_pick": true}, {"index": 1, "name": "smw (snesrev C port)", "repo": "snesrev/smw", "homepage": "https://github.com/snesrev/smw", "download_page": "https://github.com/snesrev/smw/releases", "installable": true, "vetted": true, "note": "", "requirements": null, "verified_on": "2026-11-28", "easy": false, "first_run": "Needs a one-time asset step with Python (extract_assets.bat), as its README explains.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v0.1", "regions": ["USA"], "rom_pick": false}], "yoshis_island": [{"index": 0, "name": "SMW2 Recomp", "repo": "mpolizel/SMW2Recomp", "homepage": "https://github.com/mpolizel/SMW2Recomp", "download_page": "https://github.com/mpolizel/SMW2Recomp/releases", "installable": true, "vetted": false, "note": "Builds locally on first run.", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "Pick your Yoshi's Island (USA) .sfc when asked. It builds once (a few minutes), then plays.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v0.2.1", "regions": ["USA"], "rom_pick": true}], "sml": [{"index": 0, "name": "Super Mario Land Recomp", "repo": "omegakatana92/Super-Mario-Land-Recomp", "homepage": "https://github.com/omegakatana92/Super-Mario-Land-Recomp", "download_page": "https://github.com/omegakatana92/Super-Mario-Land-Recomp/releases", "installable": true, "vetted": false, "note": "", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "If it asks for a ROM, pick your Super Mario Land .gb.", "needs_extracted": false, "archive": "zip", "pinned_tag": "recomp", "regions": null, "rom_pick": true}], "sml2": [{"index": 0, "name": "Six Golden Coins (sml2-rs)", "repo": "patricksmill/sml2-rs", "homepage": "https://github.com/patricksmill/sml2-rs", "download_page": "https://github.com/patricksmill/sml2-rs/releases", "installable": true, "vetted": false, "note": "", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "Settings > Game > Import ROM... and pick your .gb. It restarts by itself.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v0.3.1", "regions": null, "rom_pick": true}], "sm64": [{"index": 0, "name": "sm64coopdx", "repo": "coop-deluxe/sm64coopdx", "homepage": "https://github.com/coop-deluxe/sm64coopdx", "download_page": "https://github.com/coop-deluxe/sm64coopdx/releases", "installable": true, "vetted": true, "note": "Needs a US .z64 dump of your own cartridge.", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "First start asks for your US .z64. Pick the file CoinBlock Launcher shows.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v1.5.1", "regions": ["USA"], "rom_pick": true}], "sms": [{"index": 0, "name": "SMS Launcher (Sunshine PC port)", "repo": "chasem-dev/sms-launcher", "homepage": "https://github.com/chasem-dev/sms-launcher", "download_page": "https://github.com/chasem-dev/sms-launcher/releases", "installable": true, "vetted": false, "note": "Made for GMSE01 rev 0.", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "In the launcher: Download setup files, then Choose disc image and pick your GMSE01 disc. It builds once.", "needs_extracted": false, "archive": "file", "pinned_tag": "v1.2.0", "regions": ["USA"], "rom_pick": true}], "nsmb_ds": [{"index": 0, "name": "NSMB DS VanillaPlus", "repo": "xcoffeetommyx/NSMB-DS-VanillaPlus-Releases", "homepage": "https://github.com/xcoffeetommyx/NSMB-DS-VanillaPlus-Releases", "download_page": "https://github.com/xcoffeetommyx/NSMB-DS-VanillaPlus-Releases/releases", "installable": true, "vetted": false, "note": "Needs a clean USA ROM.", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "The builder opens: browse for your .nds, press Build, then Play. After that CoinBlock Launcher starts the built game directly.", "needs_extracted": false, "archive": "zip", "pinned_tag": "native-v1.7", "regions": ["USA"], "rom_pick": true}], "sm64ds": [{"index": 0, "name": "Super Mario 64 DS Recomp", "repo": "mstan/supermario64dsrecomp", "homepage": "https://github.com/mstan/supermario64dsrecomp", "download_page": "https://github.com/mstan/supermario64dsrecomp/releases", "installable": true, "vetted": false, "note": "Made for the EU cartridge.", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "Nothing to do: CoinBlock Launcher puts your .nds next to it.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v0.0.4", "regions": ["Europe"], "rom_pick": false}], "sm3dl": [{"index": 0, "name": "Super Mario 3D Land Recompiled", "repo": "Okxmir/super-mario-3d-land-recompiled", "homepage": "https://github.com/Okxmir/super-mario-3d-land-recompiled", "download_page": "https://github.com/Okxmir/super-mario-3d-land-recompiled/releases", "installable": true, "vetted": false, "note": "Made for the EU cartridge (decrypted).", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "CoinBlock Launcher runs its build with your .3ds once (it downloads its own tools, takes a while), then plays.", "needs_extracted": false, "archive": "rar", "pinned_tag": "v1.1.10", "regions": ["Europe"], "rom_pick": false}], "nsmb_wii": [{"index": 0, "name": "NSMBWiicompiled", "repo": "ral1009/NSMBWiicompiled", "homepage": "https://github.com/ral1009/NSMBWiicompiled", "download_page": "https://github.com/ral1009/NSMBWiicompiled/releases", "installable": true, "vetted": false, "note": "Made for PAL SMNP01 and USA SMNE01 rev 1.", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "The setup window asks for your disc image once, then Play.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v0.3.0", "regions": ["USA", "Europe"], "rom_pick": true}, {"index": 1, "name": "NSMB Wii Recompilation", "repo": "WitherBlitz/NSMB-Wii-Recompilation", "homepage": "https://github.com/WitherBlitz/NSMB-Wii-Recompilation", "download_page": "https://github.com/WitherBlitz/NSMB-Wii-Recompilation/releases", "installable": true, "vetted": false, "note": "", "requirements": null, "verified_on": "2026-11-28", "easy": false, "first_run": "Needs the game extracted with Dolphin (Extract Entire Disc); first start asks for that folder.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v0.5.0", "regions": null, "rom_pick": true}], "smg": [{"index": 0, "name": "Nebula", "repo": "keepvaibin/nebula", "homepage": "https://github.com/keepvaibin/nebula", "download_page": "https://github.com/keepvaibin/nebula/releases", "installable": true, "vetted": false, "note": "Comes as a setup program (it can also install as a portable copy).", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "CoinBlock Launcher opens Nebula's setup: choose your disc image and Install, then Browse... to Nebula.exe.", "needs_extracted": false, "archive": "installer", "pinned_tag": "v2.0.0-beta.1", "regions": null, "rom_pick": true}], "nsmbu": [{"index": 0, "name": "NSMBU Recomp", "repo": "nsmbu-recomp/nsmbu-recomp", "homepage": "https://github.com/nsmbu-recomp/nsmbu-recomp", "download_page": "https://github.com/nsmbu-recomp/nsmbu-recomp/releases", "installable": true, "vetted": false, "note": "Vulkan; needs your own dump.", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "First start opens its installer: pick your .wua, or .wud/.wux plus keys. Takes a few minutes once.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v0.12.0", "regions": null, "rom_pick": true}], "smo": [{"index": 0, "name": "Super Odyssey PC Recomp", "repo": "Simon3Sarkis/super-odyssey-pc-recomp", "homepage": "https://github.com/Simon3Sarkis/super-odyssey-pc-recomp", "download_page": "https://github.com/Simon3Sarkis/super-odyssey-pc-recomp/releases", "installable": true, "vetted": false, "note": "", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "Choose the folder with the exefs and romfs of your own game (1.0.0, or 1.4.1 with the update applied).", "needs_extracted": true, "archive": "zip", "pinned_tag": "v1.0.8", "regions": null, "rom_pick": false}, {"index": 1, "name": "OdysseyRecomp", "repo": "rwwo8/OdysseyRecomp", "homepage": "https://github.com/rwwo8/OdysseyRecomp", "download_page": "https://github.com/rwwo8/OdysseyRecomp/releases", "installable": true, "vetted": false, "note": "", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "Choose the folder with the exefs and romfs of your own game (1.0.0, no updates).", "needs_extracted": true, "archive": "zip", "pinned_tag": "0.2.9", "regions": null, "rom_pick": false}], "smb_wonder": [{"index": 0, "name": "SuperWonders", "repo": "vfjoo888/SuperWonders", "homepage": "https://github.com/vfjoo888/SuperWonders", "download_page": "https://github.com/vfjoo888/SuperWonders/releases", "installable": true, "vetted": false, "note": "", "requirements": {"os": "Windows 10/11 64-bit", "cpu": "AVX2 support", "gpu": "Vulkan 1.3", "ram": "16 GB", "notes": "Marked provisional in the project's README."}, "verified_on": "2026-11-28", "easy": false, "first_run": "Run Start WonderBuilder.cmd, pick your ExeFS and RomFS folders and an output folder, Build, then Browse... to wonder.exe.", "needs_extracted": true, "archive": "zip", "pinned_tag": "v0.9.2", "regions": null, "rom_pick": false}], "sm3dw_bf": [{"index": 0, "name": "Super3D", "repo": "vfjoo888/Super3D", "homepage": "https://github.com/vfjoo888/Super3D", "download_page": "https://github.com/vfjoo888/Super3D/releases", "installable": true, "vetted": false, "note": "", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "Its launcher prepares the game from your ExeFS and RomFS folders.", "needs_extracted": true, "archive": "zip", "pinned_tag": "v0.3.0", "regions": null, "rom_pick": false}], "paper_mario": [{"index": 0, "name": "PaperBoat (Harbour Masters)", "repo": "HarbourMasters/PaperBoat", "homepage": "https://github.com/HarbourMasters/PaperBoat", "download_page": "https://github.com/HarbourMasters/PaperBoat/releases", "installable": true, "vetted": true, "note": "Needs the US .z64 of your own cartridge (SHA-1 3837f44c...).", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "First start asks for your US .z64. Pick the file CoinBlock Launcher shows; it extracts the assets once.", "needs_extracted": false, "archive": "zip", "pinned_tag": "1.0.3", "regions": ["USA"], "rom_pick": true}], "ttyd": [{"index": 0, "name": "Paper Cut", "repo": "LLCOOLT/paper-cut", "homepage": "https://github.com/LLCOOLT/paper-cut", "download_page": "https://github.com/LLCOOLT/paper-cut/releases", "installable": true, "vetted": false, "note": "Plays the JP (G8MJ01), US (G8ME01) and EU (G8MP01) discs (.iso, .gcm or .rvz).", "requirements": null, "verified_on": "2026-11-28", "easy": true, "first_run": "Add your disc image to its library (Add game), pick it and play.", "needs_extracted": false, "archive": "zip", "pinned_tag": "v0.6.0", "regions": ["Japan", "USA", "Europe"], "rom_pick": true}]}, "cores": {"mesen_libretro.dll": "https://docs.libretro.com/library/mesen/", "snes9x_libretro.dll": "https://docs.libretro.com/library/snes9x/", "gambatte_libretro.dll": "https://docs.libretro.com/library/gambatte/", "mupen64plus_next_libretro.dll": "https://docs.libretro.com/library/mupen64plus/"}};
  let games = null;
  const linked = { smw: true, sm64: true, smg: true, smo: true, nsmbu: true, ttyd: true, paper_mario: true };
  // file names the fake links came from (drives the region check preview)
  const linkedNames = { sm64: "Super Mario 64 (Japan).z64", smw: "Super Mario World (USA).sfc", ttyd: "Paper Mario - The Thousand-Year Door (USA).rvz", paper_mario: "Paper Mario (USA).z64" };
  const newGames = ["paper_mario", "ttyd", "super_paper_mario", "sticker_star", "color_splash", "origami_king", "ttyd_nx"];
  const keysLinked = {};
  const modeOverride = {};
  const runnersPicked = {};   // rt -> {path, args}
  const coresPicked = {};     // core name -> path
  const nativePicked = {};    // id -> {executable_path, build_tool_path, launch_args, build_args}
  const coversGot = {};
  const settings = { download_covers: true, bypass_hash_check: false, link_mode: "auto", copy_size_limit_mb: 1024, hide_launcher_while_playing: true, prefer_native: true, setup_complete: false, show_advanced: false, check_updates: true, hide_unreviewed_ports: false, acknowledged_ports: [] };
  // the version shown in the header: tools/ui_e2e.py and tools/docs_shots.py set the real one
  const VERSION = window.COINBLOCK_MOCK_VERSION || "0.0.0-dev";
  // ?update=1 pretends a newer release is out, ?crashed=1 that the last run crashed
  const MOCK_UPDATE = /[?&]update=1/.test(location.search);
  let mockCrashed = /[?&]crashed=1/.test(location.search);
  const jsErrors = [];
  let updateStaged = false;
  const visiblePorts = (lst) => (lst || []).filter((p) => p.vetted || !settings.hide_unreviewed_ports)
    .map((p) => Object.assign({}, p, { acknowledged: settings.acknowledged_ports.includes(p.repo) }));
  // mirrors coinblock/sysfiles.py (dev preview only)
  const SYS = {
    retroarch: [{ id: "disksys", label: "Famicom Disk System BIOS (disksys.rom)", need: "conditional", for_exts: [".fds"], why: "Only for .fds dumps (the Japanese Lost Levels). .nes dumps don't need it.", how: "Dump it from your own Famicom Disk System, then press Add file." }],
    cemu: [{ id: "keys_txt", label: "Wii U keys (keys.txt)", need: "conditional", for_exts: [".wud", ".wux"], why: "Only for encrypted .wud/.wux dumps. .wua and .rpx dumps don't need it.", how: "Make keys.txt from your own Wii U, then press Add file." }],
    ryujinx: [{ id: "prod_keys", label: "Switch keys (prod.keys)", need: "required", why: "Every Switch game needs it.", how: "Dump prod.keys from your own Switch, then press Add file. CoinBlock Launcher copies it to every Switch game." },
      { id: "firmware", label: "Switch firmware", need: "recommended", manual: true, why: "Many games start without it; some need it.", how: "Press Open emulator, then Actions (or Tools) > Install Firmware and pick the firmware you dumped from your own Switch." }],
    melonds: [{ id: "ds_bios", label: "DS BIOS & firmware", need: "optional", manual: true, why: "melonDS has built-in replacements, so both DS games run without them.", how: "If you have dumps from your own DS, set them in melonDS: Config > Emu settings > DS-mode." }],
    dolphin: [], azahar: [],
  };
  const NOTHING = { dolphin: "Nothing extra needed. Dolphin runs GameCube and Wii discs on its own.", azahar: "Nothing extra needed for decrypted dumps." };
  const GUIDED = { cemu: ["Open Cemu > Options > Input settings.", "Emulate: Wii U GamePad. API: XInput (Xbox pads) or SDLController (others). Pick your controller.", "Press Save (profile name: anything)."],
    melonds: ["Open melonDS > Config > Input and hotkeys.", "Choose your controller under Joystick, then click each button and press it on the pad."],
    azahar: ["Open Azahar > Emulation > Configure > Controls.", "Press Auto Map and pick your controller."],
    ryujinx: ["Open the emulator > Options > Settings > Input.", "Player 1: pick your controller under Input Device, keep the default layout, press Save."] };
  const LAYOUT = "Xbox-style pad. GameCube: buttons as labelled, RB = Z. Wii: A = A, RT = B, B = shake/spin, X/Y = 1/2, left stick = Nunchuk, LB/LT = C/Z, right stick = pointer.";
  const sysAdded = {};
  const linkedExt = { nsmbu: ".wux" };
  function checklist(rt) {
    const rg = games.filter((g) => g.emulator_fallback.runner_type === rt && linked[g.id]);
    const exts = new Set(rg.map((g) => linkedExt[g.id] || g.accepted_extensions[0]));
    const items = (SYS[rt] || []).map((it) => {
      const needed = it.need === "required" ? rg.length > 0 : it.need === "conditional" ? (it.for_exts || []).some((e) => exts.has(e)) : false;
      const present = !!sysAdded[rt + ":" + it.id] || (it.id === "prod_keys" && rg.some((g) => keysLinked[g.id]));
      return Object.assign({ for_exts: [] }, it, { present, path: present ? "C:\\Games\\CoinBlockLauncher\\emulators\\x" : "", needed_now: needed, can_add: !it.manual, manual: !!it.manual, runner_found: runnerFound(rt) });
    });
    return { runner_type: rt, items, nothing: items.length ? "" : (NOTHING[rt] || "") };
  }
  function gameChecklist(g) {
    const rt = g.emulator_fallback.runner_type, ext = linked[g.id] ? (linkedExt[g.id] || g.accepted_extensions[0]) : null;
    return checklist(rt).items.filter((it) => it.need !== "conditional" || (ext ? it.for_exts.includes(ext) : g.accepted_extensions.some((e) => it.for_exts.includes(e))))
      .map((it) => Object.assign({}, it, { needed_now: it.need === "required" || (!!ext && it.for_exts.includes(ext)) }));
  }
  const emit = (ev) => window.CoinBlock && window.CoinBlock.onEvent(ev);

  async function load() {
    if (games) return games;
    const m = await (await fetch("../manifest/games_manifest.json")).json();
    games = m.games;
    return games;
  }
  const base = (p) => (p || "").split(/[\\/]/).pop();
  const fmt = (t) => (t || []).map((a) => (/\s/.test(a) || a === "" ? `"${a}"` : a)).join(" ");
  const parse = (s) => { const out = []; const re = /"([^"]*)"|(\S+)/g; let m; while ((m = re.exec(s || ""))) out.push(m[1] !== undefined ? m[1] : m[2]); return out; };

  function runnerFound(rt) { return !!(runnersPicked[rt] && runnersPicked[rt].path); }
  function coreFound(name) { return !!coresPicked[name] || runnerFound("retroarch"); }
  function nativeFound(id) { return !!(nativePicked[id] && nativePicked[id].executable_path); }

  function view(g) {
    const emu = g.emulator_fallback, core = base(emu.core_path);
    const emuOk = runnerFound(emu.runner_type) && (!core || coreFound(core));
    const natOk = nativeFound(g.id);
    const mode = modeOverride[g.id] || (natOk && settings.prefer_native ? "native" : "emulator");
    let st = "needs_file";
    if (linked[g.id]) {
      if (g.requires_prod_keys && !keysLinked[g.id]) st = "needs_keys";
      else st = (mode === "native" ? natOk : emuOk) ? "ready" : "no_runner";
    }
    const labels = { needs_file: "NEEDS FILE", ready: "READY", needs_keys: "NEEDS KEYS", no_runner: "NO RUNNER", needs_setup: "SETUP" };
    return {
      id: g.id, title: g.title, platform: g.platform, era_group: g.era_group, era_label: ERAS[g.era_group],
      release_year: g.release_year, accepted_extensions: g.accepted_extensions, requires_prod_keys: g.requires_prod_keys,
      has_reference_hash: false, notes: g.notes, native_notes: g.native_port.notes, emulator_notes: emu.notes,
      busy: false, mode, mode_label: mode === "native" ? "NATIVE" : "EMULATOR", status: st, status_label: labels[st],
      linked: !!linked[g.id], keys_ok: !g.requires_prod_keys || !!keysLinked[g.id],
      file: linked[g.id] ? { path: `C:\\Games\\CoinBlockLauncher\\user_files\\${g.id}\\dump${g.accepted_extensions[0]}`, sha256: "0".repeat(64), hash_status: "no_reference", link_mode: "copy" } : null,
      native: { configured: true, executable_found: natOk, build_tool_found: false, status: g.native_port.status, project_hint: g.native_port.project_hint },
      emulator: { configured: true, executable_found: runnerFound(emu.runner_type), core_found: !core || coreFound(core), runner_type: emu.runner_type },
      bypass_hash_check: false, mode_override: modeOverride[g.id] || null, checklist: gameChecklist(g),
      series: g.series || "mario", series_label: SERIES[g.series || "mario"], cover_source: !!g.cover_art,
      ...regionInfo(g),
    };
  }

  function regionsOf(name) {
    const m = /\(([^)]*)\)/.exec(name || "");
    if (!m) return [];
    return m[1].split(/\s*,\s*/).map((p) => ({ usa: "USA", europe: "Europe", japan: "Japan", world: "World" })[p.toLowerCase()]).filter(Boolean);
  }
  function regionInfo(g) {
    const ports = OFFICIAL.ports[g.id] || [];
    const pidx = (nativePicked[g.id] || {}).port_index;
    const port = ports[pidx !== undefined ? pidx : 0];
    const wanted = port ? port.regions : null;
    const have = linked[g.id] ? regionsOf(linkedNames[g.id]) : [];
    const ok = !wanted || !have.length ? null : have.includes("World") || wanted.includes("World") || have.some((r) => wanted.includes(r));
    return { native_port_name: port ? port.name : "", native_regions: wanted || null, file_regions: have, region_ok: ok };
  }

  function overview() {
    const order = Object.keys(CATALOG);
    const rts = [...new Set(games.map((g) => g.emulator_fallback.runner_type))].sort((a, b) => order.indexOf(a) - order.indexOf(b));
    const runners = rts.map((rt) => {
      const rg = games.filter((g) => g.emulator_fallback.runner_type === rt);
      const cat = CATALOG[rt] || { label: rt, exe: rt + ".exe", hint: "" };
      const picked = runnersPicked[rt] || {};
      const coreNames = [...new Set(rg.map((g) => base(g.emulator_fallback.core_path)).filter(Boolean))];
      const cores = coreNames.map((name) => {
        const cg = rg.filter((g) => base(g.emulator_fallback.core_path) === name);
        const src = coresPicked[name] ? "user" : runnerFound("retroarch") ? "runner_folder" : "manifest_missing";
        return { name, label: CORE_LABELS[name] || name, systems: [...new Set(cg.map((g) => g.platform))], game_count: cg.length,
          path: coresPicked[name] || (runnerFound("retroarch") ? picked.path.replace(/[^\\]+$/, "cores\\" + name) : rg[0].emulator_fallback.core_path),
          source: src, found: src !== "manifest_missing", user_path: coresPicked[name] || "", hint: `Pick ${name} (in RetroArch's cores folder).`, installable: true, docs: OFFICIAL.cores[name] || "" };
      });
      const found = !!picked.path;
      const dflt = fmt(rg[0].emulator_fallback.args_template);
      return { runner_type: rt, label: cat.label, hint: cat.hint, exe_names: [cat.exe], systems: [...new Set(rg.map((g) => g.platform))],
        game_count: rg.length, path: picked.path || rg[0].emulator_fallback.executable_path, source: found ? "user" : "manifest_missing",
        found, user_path: picked.path || "", manifest_path: rg[0].emulator_fallback.executable_path,
        args: picked.args ? fmt(picked.args) : dflt, default_args: dflt, args_overridden: !!picked.args, cores, ready: found && cores.every((c) => c.found), info: OFFICIAL.emu[rt] || {},
        checklist: checklist(rt), controller: { auto: rt === "retroarch" || rt === "dolphin", steps: GUIDED[rt] || [], layout: rt === "dolphin" ? LAYOUT : "" } };
    });
    const natives = games.map((g) => ({ id: g.id, title: g.title, status: g.native_port.status, found: nativeFound(g.id), source: nativeFound(g.id) ? "user" : "manifest_missing", path: (nativePicked[g.id] || {}).executable_path || "", ports: visiblePorts(OFFICIAL.ports[g.id]) }));
    const anyPicked = Object.keys(runnersPicked).length + Object.keys(coresPicked).length + Object.keys(nativePicked).length > 0;
    return { runners, natives, any_configured: anyPicked, setup_complete: settings.setup_complete, emulators_dir: "C:\\Games\\CoinBlockLauncher\\emulators", native_ports_dir: "C:\\Games\\CoinBlockLauncher\\native_ports" };
  }
  function nativeCfg(id) {
    const g = games.find((x) => x.id === id), n = g.native_port, p = nativePicked[id] || {};
    return { game_id: id, status: n.status, project_hint: n.project_hint,
      executable_path: p.executable_path || n.executable_path, executable_source: p.executable_path ? "user" : "manifest_missing", executable_found: !!p.executable_path,
      user_executable_path: p.executable_path || "", manifest_executable_path: n.executable_path,
      build_tool_path: p.build_tool_path || n.build_tool_path, build_tool_source: p.build_tool_path ? "user" : (n.build_tool_path ? "manifest_missing" : "none"),
      build_tool_found: !!p.build_tool_path, user_build_tool_path: p.build_tool_path || "", manifest_build_tool_path: n.build_tool_path,
      launch_args: p.launch_args ? fmt(p.launch_args) : fmt(n.launch_args_template), build_args: p.build_args ? fmt(p.build_args) : fmt(n.build_args_template),
      default_launch_args: fmt(n.launch_args_template), default_build_args: fmt(n.build_args_template),
      launch_args_overridden: !!p.launch_args, build_args_overridden: !!p.build_args, ports: visiblePorts(OFFICIAL.ports[id]), port_index: p.port_index != null ? p.port_index : null };
  }
  const changed = (extra) => { emit({ type: "library_changed" }); return Object.assign({ ok: true, setup: overview() }, extra || {}); };

  window.CoinBlockMockApi = {
    async get_library() { const gs = await load(); return { ok: true, version: VERSION, games: gs.map(view), eras: ERAS, series: SERIES, settings, running: null, base_dir: "C:\\Games\\CoinBlockLauncher", first_run: true, new_games: newGames.splice(0) }; },
    async reload_manifest() { return this.get_library(); },
    async get_settings() { return { ok: true, settings }; },
    async set_settings(c) { Object.assign(settings, c); return { ok: true, settings }; },
    async set_mode(id, m) { modeOverride[id] = m === "auto" ? null : m; return { ok: true }; },
    async set_bypass() { return { ok: true }; },
    async get_cover(id) { await load(); const g = games.find((x) => x.id === id); return settings.download_covers !== false && coversGot[id] && g && g.cover_art && g.cover_art.system !== "wikipedia" ? `https://raw.githubusercontent.com/libretro-thumbnails/${g.cover_art.system}/master/Named_Boxarts/${encodeURIComponent(g.cover_art.names[0].replace(/[&*\/:`<>?\\|"]/g, "_"))}.png` : null; },
    async fetch_covers(force) {
      await load();
      const todo = games.filter((g) => g.cover_art && (force || !coversGot[g.id]));
      todo.forEach((g, i) => setTimeout(() => { coversGot[g.id] = true; emit({ type: "cover_ready", game_id: g.id }); if (i === todo.length - 1) emit({ type: "covers_done", fetched: todo.length, missing: 0, failed: 0 }); }, 40 * i));
      return { ok: true, started: todo.length, busy: todo.length > 0 };
    },
    async set_drop_target() { return { ok: true }; },
    async pick_game_file(id) {
      let p = 0;
      const t = setInterval(() => {
        p += 20;
        emit({ type: "ingest_progress", game_id: id, done: p, total: 100, percent: p });
        if (p >= 100) { clearInterval(t); linked[id] = true; emit({ type: "ingest_done", game_id: id, message: "Linked (mock).", sha256: "f".repeat(64), link_mode: "copy", path: "mock" }); }
      }, 200);
      return { ok: true };
    },
    async pick_keys_file(id) { keysLinked[id] = true; return { ok: true }; },
    async play() { return { ok: false, error: "Mock backend: launching is disabled." }; },
    async unlink(id) { delete linked[id]; return { ok: true }; },
    async run_setup() { return { ok: false, error: "mock" }; },
    async cancel_setup() { return { ok: true }; }, async cancel_ingest() { return { ok: true }; },
    async open_mods_folder() { return { ok: true }; }, async open_saves_folder() { return { ok: true }; },
    async open_game_folder() { return { ok: true }; }, async open_data_folder() { return { ok: true }; },
    async stop_game() { return { ok: true }; },

    // ---- emulators & ports ----
    async get_setup() { await load(); return { ok: true, setup: overview(), first_run: true }; },
    async pick_runner(rt) { const c = CATALOG[rt] || { label: rt, exe: rt + ".exe" }; return this.set_runner_path(rt, `D:\\Emulators\\${c.label.split(" ")[0]}\\${c.exe}`); },
    async set_runner_path(rt, path) {
      if (!/\.exe$/i.test(path)) return { ok: false, error: `${base(path)} is not a program (.exe).` };
      runnersPicked[rt] = Object.assign(runnersPicked[rt] || {}, { path }); return changed({ path });
    },
    async clear_runner(rt) { if (runnersPicked[rt]) delete runnersPicked[rt].path; if (runnersPicked[rt] && !runnersPicked[rt].args) delete runnersPicked[rt]; return changed(); },
    async set_runner_args(rt, args) {
      runnersPicked[rt] = runnersPicked[rt] || {};
      if (args === null || String(args).trim() === "") delete runnersPicked[rt].args; else runnersPicked[rt].args = parse(args);
      return changed();
    },
    async pick_core(name) { coresPicked[name] = `D:\\Emulators\\RetroArch\\cores\\${name}`; return changed(); },
    async set_core_path(name, path) { coresPicked[name] = path; return changed(); },
    async clear_core(name) { delete coresPicked[name]; return changed(); },
    async auto_detect() {
      await load();
      const found = [];
      for (const rt of ["retroarch", "dolphin"]) if (!runnerFound(rt)) {
        runnersPicked[rt] = Object.assign(runnersPicked[rt] || {}, { path: `C:\\Games\\CoinBlockLauncher\\emulators\\${CATALOG[rt].label}\\${CATALOG[rt].exe}` });
        found.push({ kind: "runner", id: rt, label: CATALOG[rt].label, path: runnersPicked[rt].path });
      }
      return changed({ found });
    },
    async open_url() { return { ok: true }; },
    async get_checklist(rt) { await load(); return { ok: true, checklist: checklist(rt) }; },
    async pick_system_file(rt, id) {
      await load();
      if (id === "prod_keys") { let n = 0; for (const g of games) if (g.requires_prod_keys) { keysLinked[g.id] = true; n++; } sysAdded[rt + ":" + id] = true; return changed({ added: { copied_to: "", games: n } }); }
      if (!runnerFound(rt)) return { ok: false, error: "Install or pick the emulator first, so CoinBlock Launcher knows where to put the file." };
      sysAdded[rt + ":" + id] = true; return changed({ added: { copied_to: "C:\\Games\\CoinBlockLauncher\\emulators\\x", games: 0 } });
    },
    async setup_controller(rt) {
      if (!runnerFound(rt)) return { ok: false, error: "Install or pick the emulator first." };
      if (rt === "retroarch") return { ok: true, result: { auto: true, done: true, message: "RetroArch: fullscreen on, controllers detected automatically.", steps: [] } };
      if (rt === "dolphin") return { ok: true, result: { auto: true, done: true, message: "Dolphin: controller layout written.", layout: LAYOUT, steps: [] } };
      return { ok: true, result: { auto: false, done: false, message: "", steps: GUIDED[rt] || [] } };
    },
    // Controllers window: one fake off-brand pad; the "wizard" advances on its own.
    _pads: { mapped: false, wiz: null, result: null },
    _padState() {
      const P = this._pads;
      if (P.wiz) {
        P.wiz.ticks++;
        if (P.wiz.ticks % 8 === 0) P.wiz.step++;
        if (P.wiz.step > 16) { P.wiz = null; P.mapped = true; P.result = { ok: true, message: "Saved: Controller now works in games CoinBlock Launcher starts." }; }
      }
      const wizard = P.wiz ? { device: "Controller", step: P.wiz.step, total: 16, prompt: "Press A", phase: P.wiz.ticks % 8 < 2 ? "release" : "listen", mapped: P.wiz.step - 1 } : null;
      return { ok: true, running: true, error: "", wizard, result: P.result, saved: [],
        devices: [{ id: 0, name: "Controller", guid: "03000000790000000600000000000000", buttons: 13, axes: 4, hats: 1, standard: false, mapped: P.mapped }] };
    },
    async controllers_open() { return this._padState(); },
    async controllers_poll() { return this._padState(); },
    async controllers_map() { this._pads.result = null; this._pads.wiz = { step: 1, ticks: 0 }; return { ok: true }; },
    async controllers_skip() { if (this._pads.wiz) this._pads.wiz.step++; return { ok: true }; },
    async controllers_cancel() { if (this._pads.wiz) { this._pads.wiz = null; this._pads.result = { ok: false, message: "Cancelled." }; } return { ok: true }; },
    async controllers_forget() { this._pads.mapped = false; return this._padState(); },
    async controllers_close() { return { ok: true }; },
    async open_runner(rt) { return runnerFound(rt) ? { ok: true } : { ok: false, error: "Install or pick the emulator first." }; },
    async installs_running() { return { ok: true, keys: [] }; },
    _fakeInstall(key, finish) {
      let p = 0;
      const t = setInterval(() => {
        p += 25;
        emit({ type: "install_progress", key, percent: p, message: `Downloading… ${p}%` });
        if (p >= 100) { clearInterval(t); const msg = finish(); emit({ type: "install_done", key, ok: true, message: msg, setup: overview(), native: key.startsWith("native:") ? nativeCfg(key.slice(7)) : undefined }); emit({ type: "library_changed" }); }
      }, 250);
      return { ok: true, key };
    },
    async install_runner(rt) { await load(); const e = OFFICIAL.emu[rt]; return this._fakeInstall("runner:" + rt, () => { runnersPicked[rt] = Object.assign(runnersPicked[rt] || {}, { path: `C:\\Games\\CoinBlockLauncher\\emulators\\${rt}\\${e.exe_name}` }); return `${e.name} installed (mock).`; }); },
    async install_core(name) { return this._fakeInstall("core:" + name, () => { coresPicked[name] = `C:\\Games\\CoinBlockLauncher\\emulators\\RetroArch\\cores\\${name}`; return `${name} installed (mock).`; }); },
    async port_gate(id, idx) {
      await load();
      const p = (OFFICIAL.ports[id] || [])[idx];
      if (!p) return { ok: false, error: "Unknown port." };
      const acked = settings.acknowledged_ports.includes(p.repo);
      return { ok: true, vetted: p.vetted, acknowledged: acked, hidden: !p.vetted && !!settings.hide_unreviewed_ports, needs_ack: !p.vetted && !acked, name: p.name, repo: p.repo };
    },
    async ack_port(id, idx) { const g = await this.port_gate(id, idx); if (!g.ok) return g; if (!settings.acknowledged_ports.includes(g.repo)) settings.acknowledged_ports.push(g.repo); return { ok: true, acknowledged: true }; },
    async install_port(id, idx) {
      const g = await this.port_gate(id, idx);
      if (!g.ok) return g;
      if (g.hidden) return { ok: false, error: "Unreviewed community ports are hidden in Settings. Turn that off to install this one." };
      if (g.needs_ack) return { ok: false, needs_ack: true, error: `${g.name} is a community build CoinBlock Launcher hasn't reviewed. Confirm first.` };
      return this._installPort(id, idx);
    },
    // ---- updates / diagnostics (mirrors coinblock/api.py) ----
    async get_app_info() { return { ok: true, version: VERSION, mode: "portable", crashed: mockCrashed, crash_kind: mockCrashed ? "python" : "", after_update: null, check_updates: settings.check_updates !== false, logs_folder: "C:\\Games\\CoinBlockLauncher\\user_files\\logs" }; },
    async check_update(manual) {
      if (!manual && settings.check_updates === false) return { ok: true, update: { status: "off", current: VERSION } };
      if (!MOCK_UPDATE) return { ok: true, update: { ok: true, status: "current", current: VERSION, latest: VERSION, can_self_update: true, mode: "portable" } };
      return { ok: true, update: { ok: true, status: "newer", current: VERSION, latest: "2099.01.01", tag: "v2099.01.01", name: "CoinBlock Launcher 2099.01.01",
        url: "https://github.com/martinnicev/CoinBlockLauncher/releases/tag/v2099.01.01", can_self_update: true, mode: "portable",
        notes: "**Download `CoinBlockLauncher.zip`** or the installer.\n\n### What's new\n- **Mock update** for the UI check: nothing real is downloaded\n- Banner, download progress and Restart now\n\nWindows may say \"unknown publisher\"." } };
    },
    async start_update() {
      if (!MOCK_UPDATE) return { ok: false, error: "No newer version to install. Press Check now first." };
      let p = 0;
      const t = setInterval(() => {
        p = Math.min(100, p + 25);
        emit({ type: "update_progress", percent: p, message: `Downloading CoinBlockLauncher.zip… ${p}%` });
        if (p >= 100) { clearInterval(t); updateStaged = true; emit({ type: "update_ready", version: "2099.01.01" }); }
      }, 60);
      return { ok: true, started: true };
    },
    async restart_to_update() { return updateStaged ? { ok: true } : { ok: false, error: "The update isn't downloaded yet." }; },
    async open_release_page() { return { ok: true }; },
    async get_diagnostics() { return { ok: true, text: this._diag() }; },
    _diag() { return `CoinBlock Launcher ${VERSION} (portable)\nSystem: Windows 11 (build 26100)\nControllers seen: none\nEmulators / ports found: none\n\n--- last 200 log lines ---\n${jsErrors.map((e) => "JS error: " + e.message).join("\n")}\n`; },
    async copy_diagnostics() { return { ok: true, text: this._diag(), copied: true }; },
    async open_logs_folder() { return { ok: true, path: "C:\\Games\\CoinBlockLauncher\\user_files\\logs" }; },
    async dismiss_crash_note() { mockCrashed = false; return { ok: true }; },
    async log_js_error(info) { jsErrors.push(info || {}); return { ok: true }; },
    _jsErrors() { return jsErrors; },
    async _installPort(id, idx) { await load(); const p = OFFICIAL.ports[id][idx]; return this._fakeInstall("native:" + id, () => { nativePicked[id] = Object.assign(nativePicked[id] || {}, { executable_path: `C:\\Games\\CoinBlockLauncher\\native_ports\\${id}\\game.exe`, port_index: idx }); return `${p.name} installed (mock).`; }); },
    _bestPort(id, community) {
      const c = (OFFICIAL.ports[id] || []).filter((p) => p.installable && p.easy && p.archive !== "installer" && (community || p.vetted));
      c.sort((a, b) => (a.vetted === b.vetted ? a.index - b.index : (a.vetted ? -1 : 1)));
      return c[0] || null;
    },
    _needed(scope, community = true) {
      const gs = games.filter((g) => (Array.isArray(scope) ? scope.includes(g.id) : scope === "all" || linked[g.id]));
      const ports = [], emuGames = [];
      for (const g of gs) {
        if (nativeFound(g.id) && settings.prefer_native) continue;
        const p = settings.prefer_native ? this._bestPort(g.id, community) : null;
        if (p) { ports.push({ game_id: g.id, index: p.index, name: p.name, title: g.title, vetted: p.vetted }); if (!p.needs_extracted) continue; }
        emuGames.push(g);
      }
      const rts = [...new Set(emuGames.map((g) => g.emulator_fallback.runner_type))].filter((rt) => !runnerFound(rt));
      const files = [];
      for (const rt of Object.keys(SYS)) for (const it of checklist(rt).items) if (it.needed_now && !it.present) files.push({ runner_type: rt, id: it.id, label: it.label });
      const pl = ports.length ? [ports.length > 1 ? `native ports for ${ports.length} games` : `the ${ports[0].name} native port`] : [];
      return { ports, unvetted: ports.filter((p) => !p.vetted).length, runners: rts, cores: [], vcredist: false, files, labels: pl.concat(rts.map((rt) => OFFICIAL.emu[rt].name)) };
    },
    async port_trust(gameId, idx) { await load(); return { ok: true, trust: { repo: "someone/" + gameId + "-recomp", age_days: 24, stars: 12, archived: false, pinned_tag: "v1.0.0", warning: "Be careful: the project is only 24 days old." } }; },
    async get_needed(scope) { await load(); return { ok: true, needed: this._needed(scope, !settings.hide_unreviewed_ports) }; },
    async install_needed(scope, community = false) {
      await load();
      const need = this._needed(scope, community && !settings.hide_unreviewed_ports), keys = [];
      for (const p of need.ports) if (!p.vetted) await this.ack_port(p.game_id, p.index);
      for (const p of need.ports) keys.push((await this._installPort(p.game_id, p.index)).key);
      for (const rt of need.runners) keys.push((await this.install_runner(rt)).key);
      return { ok: true, keys, errors: [], needed: need };
    },
    async pick_tools_folder() { await load(); runnersPicked.dolphin = { path: "D:\\Tools\\Dolphin\\Dolphin.exe" }; nativePicked.sm64 = { executable_path: "D:\\Tools\\sm64coopdx\\sm64coopdx.exe", port_index: 0 }; emit({ type: "library_changed" }); return { ok: true, setup: overview(), found: [{ kind: "runner", id: "dolphin", label: "Dolphin", path: "D:\\Tools\\Dolphin\\Dolphin.exe" }, { kind: "native", id: "sm64", label: "Super Mario 64", path: "D:\\Tools\\sm64coopdx\\sm64coopdx.exe" }] }; },
    async reveal_game_file(id) { return linked[id] ? { ok: true, path: "D:\\Games\\x" } : { ok: false, error: "Link your game file first." }; },
    async pick_scan_folder() {
      await load();
      const names = { smb1: "Super Mario Bros. (World).nes", smb3: "Super Mario Bros. 3 (USA).nes", sms: "Super Mario Sunshine (USA).rvz", smg: "Super Mario Galaxy (USA).iso", smo: "Super Mario Odyssey.nsp", sm64: "Super Mario 64 (Japan).z64", paper_mario: "Paper Mario (Europe) (En,Fr,De,Es).z64", sticker_star: "Paper Mario - Sticker Star (USA) (En,Fr,Es).3ds" };
      const matches = Object.entries(names).map(([id, name]) => { const ri = regionInfo(games.find((g) => g.id === id)); const regions = regionsOf(name); return { game_id: id, title: games.find((g) => g.id === id).title, name, path: "D:\\Games\\" + name, size: 4.2e7 + name.length * 1e6, others: 0, already_linked: !!linked[id], regions, native_port_name: ri.native_port_name, native_regions: ri.native_regions, region_ok: !ri.native_regions || !regions.length ? null : regions.some((r) => ri.native_regions.includes(r)) }; });
      return { ok: true, folder: "D:\\Games", files_seen: 1834, truncated: false, matches, keys: ["D:\\Games\\Switch\\prod.keys"], needs_keys: ["smo"] };
    },
    async link_many(items, keysPath) {
      let i = 0;
      const next = () => {
        if (i >= items.length) { emit({ type: "batch_done", total: items.length }); emit({ type: "library_changed" }); return; }
        const it = items[i++];
        emit({ type: "batch_progress", index: i, total: items.length, title: it.game_id });
        linked[it.game_id] = true; if (keysPath) keysLinked[it.game_id] = true;
        emit({ type: "ingest_done", game_id: it.game_id, message: "Linked (mock).", sha256: "f".repeat(64), link_mode: "copy", path: it.path });
        setTimeout(next, 150);
      };
      setTimeout(next, 100);
      return { ok: true, started: items.length };
    },
    async complete_setup(done) { settings.setup_complete = done !== false; return { ok: true, settings }; },
    async get_native_config(id) { await load(); return { ok: true, native: nativeCfg(id) }; },
    async set_native_config(id, changes) {
      const p = (nativePicked[id] = nativePicked[id] || {});
      for (const [k, v] of Object.entries(changes || {})) {
        if (k === "executable_path" || k === "build_tool_path") { if (!v) delete p[k]; else p[k] = v; }
        else if (k === "launch_args" || k === "build_args") {
          const g = games.find((x) => x.id === id), dflt = g.native_port[k === "launch_args" ? "launch_args_template" : "build_args_template"] || [];
          if (v === null || JSON.stringify(parse(v)) === JSON.stringify(dflt)) delete p[k]; else p[k] = parse(v);
        }
      }
      if (!Object.keys(p).length) delete nativePicked[id];
      emit({ type: "library_changed" });
      return { ok: true, native: nativeCfg(id) };
    },
    async pick_native_file(id, field) {
      return this.set_native_config(id, { [field]: field === "executable_path" ? `D:\\Ports\\${id}\\${id}.exe` : `D:\\Ports\\${id}\\setup.bat` });
    },
  };
})();
