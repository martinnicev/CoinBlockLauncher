# MarioHub

[![Build](https://github.com/martinnicev/MarioHub/actions/workflows/build.yml/badge.svg)](https://github.com/martinnicev/MarioHub/actions/workflows/build.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)

**[⬇ Download MarioHub for Windows](https://github.com/martinnicev/MarioHub/releases/latest)** · [Project page](https://martinnicev.github.io/MarioHub/) · [Is it safe?](SECURITY.md)

> **Safe by design:** portable (no installer, no registry), no telemetry, open source, built publicly by GitHub Actions with a signed build attestation and SHA-256 checksums. [How to verify →](SECURITY.md)

![MarioHub quick start](docs/img/start.png)

A Windows desktop launcher for the **mainline Mario platformers**. It runs a game through a **native PC port or static recompilation when you have one**, and falls back to a **configured emulator** when you don't.

**Bring Your Own Files (BYOF).** MarioHub ships **no** ROMs, disc images, NSP/XCI files, BIOS, firmware, keys or game assets, and it never downloads any. You link dumps of games you own, made from your own hardware.

---

## 1. For players (no Python needed)

You only need **`MarioHub.exe`**. No Python, no installer, no editing JSON or folders.

1. **Put `MarioHub.exe` in a folder of its own** that you can write to, for example `D:\Games\MarioHub\`. Avoid `Program Files`. On first start it creates its folders next to itself, so replacing the exe later never loses anything.
2. **Press Find my games** and pick the folder with your own game files. That's the only choice you have to make.
3. **Untick anything you don't want, then press Set them up.** MarioHub links the games and installs what each one needs: the native PC version where one exists, an emulator only where none does. One tick box decides whether newer fan-made PC versions are used. A single progress bar shows the downloads.
4. **Add anything from your own console** that it asks for (Switch `prod.keys`, Wii U `keys.txt`, FDS BIOS), then **Start playing**.

Already have emulators or ports? Use **I already have emulators or ports** on the first screen and pick their folder. Prefer full control? **Set it up myself** shows the manual steps, turns on advanced options and opens Emulators & Ports. Skipped the start screen? The library shows a **Find my games** banner until a game is linked.

The app starts in **simple mode**: file paths, launch arguments, hashes and data folders stay hidden. Turn on **Settings → Show advanced options** to see them.

Games, ports and emulators start without a black console window; their output goes to `user_files\_mariohub\logs\`.

WebView2 comes with Windows 11. If the window stays blank, install the *Microsoft Edge WebView2 Runtime* from Microsoft.

MarioHub downloads only official emulator and port builds from their own release pages. It ships **no** games, ROMs, BIOS, firmware or keys and never downloads any: those come from your own console.

---

## 2. Emulators & Ports screen

| Runner | Systems | What to pick |
|---|---|---|
| RetroArch | NES, Famicom Disk System, SNES, Game Boy, N64 | `retroarch.exe`, plus one core `.dll` per system: `mesen_libretro.dll`, `snes9x_libretro.dll`, `gambatte_libretro.dll`, `mupen64plus_next_libretro.dll`. Cores inside RetroArch's own `cores\` folder are found automatically. |
| Dolphin | GameCube, Wii | `Dolphin.exe` |
| Cemu | Wii U | `Cemu.exe` |
| melonDS | DS | `melonDS.exe` |
| Azahar (Citra family) | 3DS | `azahar.exe` (older builds: `citra-qt.exe`) |
| Switch emulator (Ryujinx family) | Switch | `Ryujinx.exe`. Another Switch emulator works too: pick its exe and adjust its launch arguments. |

Each row shows **Found** / **Not set** / **Missing** (a file you picked was moved), with **Browse…** and **Clear**. *Advanced: launch arguments* lets you change the command line with **Save** / **Reset** (the manifest default is shown underneath).

**Auto-detect** looks a few folders deep in `emulators\` and `native_ports\` next to MarioHub, plus a few usual install folders (for example `%ProgramFiles%\Dolphin-x64`, `C:\RetroArch-Win64`, Steam's RetroArch). It only fills in what isn't found yet and never replaces something you picked. For native ports it takes `native_ports\<game_id>\` when exactly one `.exe` is in there.

### One-click install, or "already have the tools?"

Every emulator row has **Install**: MarioHub downloads the project's official Windows build (newest GitHub release where the project uses GitHub, otherwise the pinned official URL) into `emulators\<name>\`, unpacks it, creates the portable-mode file/folder the project documents, and sets the path. RetroArch's Install also adds the four cores; each core also has **Install core**. Already have them? Use **Auto-detect** or **Already have it? Browse…**.

`.7z`/`.rar` downloads (RetroArch, Dolphin, one 3DS port) are unpacked with 7-Zip if installed, otherwise Windows' own `tar.exe`. If neither can, MarioHub says so and the **Download page** button is the fallback.

Each row's *setup steps & system requirements* panel lists the official setup steps, the published requirements ("Not stated" where the project publishes none) and buttons for the download page, website and requirements source. Checked 2026-11-28.

| Emulator | Official page | OS | CPU | GPU | RAM | Requirements from |
|---|---|---|---|---|---|---|
| RetroArch 1.22.2 | [download](https://www.retroarch.com/?page=platforms) | Windows 7 to 11 (64-bit build) | Not stated | Not stated | Not stated | [source](https://www.retroarch.com/?page=platforms) |
| Dolphin 2609b | [download](https://dolphin-emu.org/download/) | Windows 10 or newer, 64-bit only | Fast single-core speed; 4+ cores ideal (no hard minimum) | DirectX 11.1 and OpenGL 4.4 | 2 GB or more | [source](https://dolphin-emu.org/docs/faq/) |
| Cemu 2.6 | [download](https://github.com/cemu-project/Cemu/releases) | Windows 7 x64 or newer | Not stated | OpenGL 4.5 or Vulkan 1.2 | 4 GB minimum, 8 GB+ recommended | [source](https://cemu.info/) |
| melonDS 1.1 | [download](https://melonds.kuribo64.net/downloads.php) | Not stated | Not stated | Not stated | Not stated | [source](https://melonds.kuribo64.net/faq.php) |
| Azahar 2127.0.1 | [download](https://azahar-emu.org/pages/download/) | Windows 10 64-bit (Windows on ARM not supported) | x86-64 with SSE4.2, PassMark single-thread above 1,800 | OpenGL 4.3 or Vulkan 1.1 | 2 GB minimum, 4 GB recommended | [source](https://github.com/azahar-emu/azahar) |
| Ryubing 1.3.3 (Ryujinx fork) | [download](https://ryujinx.app/download) | Windows 10 build 19041 or newer | Recommended: Ryzen 5 3600 | OpenGL 4.5 or Vulkan 1.2 (recommended: GTX 1060 6GB) | 8 GB minimum, 16 GB recommended | [source](https://git.ryujinx.app/projects/Ryubing/wiki/Setup-&-Configuration-Guide) |

### "What it needs": BIOS, keys and firmware checklist

Each emulator row (and each game's page) shows what that emulator still needs from **your own console**, marked Needed / Recommended / Optional / Added. MarioHub works out "Needed" from the dumps you linked, so you only see what matters for you:

| Emulator | Item | When it's needed | What MarioHub does |
|---|---|---|---|
| RetroArch | `disksys.rom` (FDS BIOS) | Only for `.fds` Lost Levels dumps | **Add file…** checks the size (8,192 bytes) and copies it to RetroArch's `system\` folder |
| Cemu | `keys.txt` | Only for encrypted `.wud`/`.wux` dumps | **Add file…** checks it holds 32-character keys and copies it to Cemu's data folder (`portable\` when present) |
| Ryujinx family | `prod.keys` | Every Switch game | **Add file…** links it to all five Switch games at once and copies it to the emulator's `system\` folder |
| Ryujinx family | Firmware | Recommended | **Open emulator**, then Install Firmware from its menu |
| melonDS | DS BIOS & firmware | Optional (built-in replacements) | Steps only |
| Dolphin, Azahar | — | Nothing extra | — |

Missing "Needed" items also show in the bar above the library with an **Add** button.

### Controller & fullscreen

- **RetroArch**: after Install (or **Set up controller**), MarioHub sets `video_fullscreen` and `input_autodetect_enable` in `retroarch.cfg`, keeping all other settings. RetroArch then maps most pads from its own profiles.
- **Dolphin** (portable installs only; other installs show the steps instead): writes a GameCube pad and a Wii Remote + Nunchuk layout for an Xbox-style controller (player 1). Wii: A = A, RT = B, B = shake/spin, X/Y = 1/2, left stick = Nunchuk, LB/LT = C/Z, right stick = pointer. An existing layout is kept unless you press **Set up controller**.
- **Cemu, melonDS, Azahar, Ryujinx**: their controller files are tied to one device, so the row shows a short in-emulator setup with an **Open emulator** button.

Files MarioHub changes are backed up first as `<name>.mariohub.bak`.

### Off-brand controllers (USB N64 pads and the like)

Cheap DirectInput pads show up in Windows but most ports ignore them, because SDL (which most ports and recomps use for input) has no mapping for them. **Settings → Controllers → Map** fixes that without installing anything:

1. Press each button when MarioHub asks (Enter skips a button your pad doesn't have), then push the stick right and up.
2. The mapping is saved in `state.json` under the pad's SDL GUID.
3. Every game MarioHub starts gets it in `SDL_GAMECONTROLLERCONFIG`, so the pad shows up as a normal controller.

No driver, no virtual pad and no admin rights, so it also works on locked-down PCs (school, library). N64 layout: A → A, B → X, Z → left trigger, L/R → shoulders, C buttons → right stick, stick → left stick. Limit: games that only read XInput (Xbox) pads won't see the mapping.

MarioHub never downloads games, BIOS, firmware or keys. Only these hosts are allowed: github.com, api.github.com, objects.githubusercontent.com, release-assets.githubusercontent.com, buildbot.libretro.com, dl.dolphin-emu.org, git.ryujinx.app.

**Where choices are stored:** `user_files\_mariohub\state.json`. The manifest is never changed. When launching, MarioHub uses, in order: the path you picked (any folder, any drive) → the manifest's default path next to the exe → *not configured*. Picks inside the MarioHub folder are saved relative to it, so the whole folder can move to another drive.

---

## 3. For developers: build from source

1. Install **Python 3.10–3.13 (64-bit)** from python.org and tick *Add python.exe to PATH*.
2. Get the source folder somewhere you can write to.
3. Double-click **`build_exe.bat`**. It creates `.venv\`, installs `requirements.txt`, runs the self-tests and builds **`MarioHub.exe`** (PyInstaller, one file).
   - Bundled **inside** the exe: `ui\`, the default manifest (as `default_manifest\games_manifest.json`) and the data-folder `README.txt` files. On first start the exe copies the default manifest out next to itself if `manifest\games_manifest.json` doesn't exist there yet, and creates the empty data folders. It never overwrites an existing manifest.
   - `dist\MarioHub.exe` is the file to hand to players. It is also copied next to the script.
   - `build_exe.bat folder` makes a portable folder build instead (`MarioHub_app\` + `MarioHub.bat`). It starts faster and antivirus tools flag it less often. Its data folders live next to `MarioHub_app\`.
   - To skip building, use `run_from_source.bat` (or `python main.py`).

### Folder layout (source tree)

```
MarioHub\
├─ build_exe.bat             ← one-click build (bundles ui\ + the default manifest into the exe)
├─ run_from_source.bat
├─ main.py                   ← entry point (python main.py --check validates setup)
├─ requirements.txt
├─ mariohub\                 ← Python core
│   ├─ paths.py              data folders next to the exe; bundled resources via sys._MEIPASS; first-run seeding
│   ├─ manifest.py           load + validate games_manifest.json
│   ├─ state.py              per-user state incl. picked emulators/cores/ports (atomic JSON writes)
│   ├─ runners.py            emulator/core/port picks: validation, resolution order, auto-detect
│   ├─ hashing.py            chunked SHA-256 with progress + cancel
│   ├─ ingest.py             BYOF ingestion: ext check, zip, hash, copy/link, prod.keys
│   ├─ sysfiles.py           BIOS / keys / firmware checklist (checks + copies files the player picks)
│   ├─ autoconfig.py         controller + fullscreen setup (RetroArch, Dolphin), guided steps for the rest
│   ├─ controllers.py        off-brand pad wizard (pygame/SDL) + SDL_GAMECONTROLLERCONFIG for launched games
│   ├─ launcher.py           native-first mode logic, arg templates, processes, setup logs
│   └─ api.py                JS ⇄ Python bridge (pywebview)
├─ ui\                       ← HTML/CSS/JS dashboard, wizard and setup screen (bundled into the exe)
├─ manifest\games_manifest.json   ← game definitions + default paths/arguments (26 titles)
├─ native_ports\  emulators\  user_files\   ← user data (never inside the exe)
├─ tests\                   ← unit tests (python -m unittest discover -s tests)
└─ tools\
    ├─ generate_manifest.py  regenerate the default manifest (--force)
    └─ mock_api.js           browser preview backend (dev only)
```

`manifest\`, `native_ports\`, `emulators\` and `user_files\` are found relative to wherever `MarioHub.exe` sits. To keep the library elsewhere, set the `MARIOHUB_HOME` environment variable.

---

## 4. How a game runs: Native-First + Emulator Fallback

For each title MarioHub works out a **mode**:

| Situation | Mode |
|---|---|
| You forced *Native* or *Emulator* in the game's drawer | that mode |
| A native port exe (or its build/setup tool) is set and found, and *Prefer native* is on | **NATIVE** |
| otherwise | **EMULATOR** |

Each card shows a mode badge (**NATIVE** / **EMULATOR**) and a state badge:

| Badge | Meaning |
|---|---|
| **NEEDS FILE** | No dump linked yet. The card is dimmed and locked. |
| **NEEDS KEYS** | Switch title: link the `prod.keys` you dumped from your own console. |
| **SETUP** | The native port has a setup/recompile tool that hasn't produced the exe yet. |
| **NO RUNNER** | The emulator / port for the current mode isn't set yet (or the picked file is gone). Set it in Emulators & Ports or the game's Native port section. |
| **READY** | Press Play. |

While a game runs, MarioHub hides itself. When the game exits it comes back and takes focus again. Each run's output is saved to `user_files\_mariohub\logs\<game_id>.log`.

---

## 5. Emulators (fallback): defaults and notes

Normally you set these from **Emulators & Ports** (section 2). The table lists the manifest defaults that are used when you haven't picked anything.

| Platform | Default runner | Expected path | Default args |
|---|---|---|---|
| NES / FDS | RetroArch + Mesen core | `emulators\RetroArch\retroarch.exe`, `...\cores\mesen_libretro.dll` | `-L {core} {rom} -f` |
| SNES | RetroArch + Snes9x | `...\cores\snes9x_libretro.dll` | same |
| Game Boy | RetroArch + Gambatte | `...\cores\gambatte_libretro.dll` | same |
| N64 | RetroArch + Mupen64Plus-Next | `...\cores\mupen64plus_next_libretro.dll` | same |
| GameCube / Wii | Dolphin | `emulators\Dolphin\Dolphin.exe` | `-b -C Dolphin.Display.Fullscreen=True -e {rom}` |
| Wii U | Cemu | `emulators\Cemu\Cemu.exe` | `-f -g {rom}` |
| DS | melonDS | `emulators\melonDS\melonDS.exe` | `-f {rom}` |
| 3DS | Azahar | `emulators\Azahar\azahar.exe` | `-f {rom}` |
| Switch | Ryujinx-family (portable) | `emulators\Ryujinx\Ryujinx.exe` | `--fullscreen {rom}` |

Notes:
- **BIOS, firmware and keys are never included.** *The Lost Levels* as an `.fds` file needs the FDS BIOS (`disksys.rom`) from your own hardware in RetroArch's `system\` folder. Cemu needs your own `keys.txt` for encrypted Wii U dumps. 3DS dumps must be decrypted. melonDS works with its built-in FreeBIOS.
- **Switch:** MarioHub copies your linked `prod.keys` to where the emulator reads it before launch. If the Ryujinx you picked has a `portable\` folder next to it, that's `portable\system\`; otherwise `%APPDATA%\Ryujinx\system\`. For another Switch emulator, pick its exe and set its launch arguments under *Advanced*.
- The defaults are reasonable starting points. Emulator command lines change between versions, so check your emulator's docs if a launch fails. The exact command MarioHub ran is the first line of the game's log.

---

## 6. Native ports & static recompilations (primary)

Each manifest entry has a `native_port` block with a **`status`**:

- **`community`**: a well-known open-source PC port that you build or obtain yourself:
  - **Super Mario 64**: the *sm64coopdx / sm64ex* family of ports built from the decompilation. These extract assets from **your** US `.z64`.
  - **Super Mario World**: an open-source reverse-engineered C port (for example snesrev's `smw`) that reads **your** `smw.sfc`.
- **`placeholder`**: a configurable slot. Names like *nesrecomp*, *NSMB Wii recomp*, *super-odyssey-pc-recomp*, *SwitchRecomp* or *SuperWonders* appear in `project_hint` **only as hints. MarioHub does not claim these projects exist, are finished, or are legal where you live.** If you have a port or recomp, point the slot at it. If not, the title runs through its emulator.

To add a port (all from inside the app):

1. Open the game and go to **Native port / recomp**.
2. **Executable → Browse…** and pick the port's `.exe` (any folder). Or copy it into `native_ports\<game_id>\` and press **Auto-detect** in Emulators & Ports.
3. Adjust **Launch arguments** if the port needs them (default `{rom}`), then **Save**. **Reset** goes back to the manifest defaults.
4. **Optional setup / recompile step:** if the port is built or prepared from your dump (asset extraction, static recompilation), pick its **Build / setup tool** (`.exe`, `.bat` or `.cmd`) and set **Build arguments**, e.g. `--input {rom} --keys {keys} --out {exe_dir}`.

   After you link a dump, MarioHub runs this step in the background and streams its output live into the drawer's log. The card shows **SETUP** until the executable exists, then **READY**. You can also run it with **Run native setup**.
5. Mods go in `native_ports\<game_id>\mods`. **Open Mods folder** opens it.

Advanced users can still set defaults in the manifest (`native_port.executable_path`, `launch_args_template`, `build_tool_path`, `build_args_template`); anything picked in the app takes priority.

### Known native ports (checked 2026-11-28)

Native is the main way to play. **Install everything** picks one port per game: one that runs on its own, proven first, then the first listed. Each game's **Native port / recomp** section lists every port with **Install** and **Release page**. **"New, unreviewed"** ports are recent community builds MarioHub hasn't reviewed, so they need a second press (or one yes in Install everything). All need a dump of your own game. The first-start steps come from each project's README.

No playable PC port was found for SMB2 (USA), Super Mario Galaxy 2, Super Mario 3D World (Wii U), Super Mario All-Stars + Super Mario World, New Super Luigi U, New Super Mario Bros. U Deluxe or Super Mario 3D All-Stars; those use the emulator. The Switch ports need your game's ExeFS and RomFS folders, not the `.nsp`, so MarioHub also installs Ryujinx as their backup.

| Game | Project | Install | Status | First start |
|---|---|---|---|---|
| `smb1` | [Super Mario Bros. NES Recomp](https://github.com/mstan/SuperMarioBrosNESRecomp/releases) | one-click | new, unreviewed | First start asks for your Super Mario Bros. (World) .nes. Pick the file MarioHub shows; it's remembered. |
| `smb1` | [SMB-Vanilla (C decomp)](https://github.com/nukep/SMB-Vanilla/releases) | one-click | new, unreviewed | Nothing to do: MarioHub hands it your .nes. |
| `smas` | [Super Mario All-Stars PC Port](https://github.com/Darhkfox/SuperMarioAllStars/releases) | one-click | new, unreviewed | Nothing to do: MarioHub puts your .sfc next to it. Pick a game on its launcher. |
| `smb_lost_levels` | [SMB2 Japan FDS Recomp](https://github.com/mstan/SuperMarioBros2JapanFDSRecomp/releases) | one-click | new, unreviewed | In its launcher pick your .fds disk image, then Settings > System > Select BIOS... and pick your disksys.rom. |
| `smb3` | [Mushroom Recompiled](https://github.com/gorigamia/mushroomrecompiled/releases) | one-click | new, unreviewed | Press Select ROM and pick your .nes. It's remembered. |
| `smw` | [Super Mario World Recomp](https://github.com/mstan/SuperMarioWorldRecomp/releases) | one-click | new, unreviewed | First start opens a file picker: pick your Super Mario World (USA) .sfc/.smc. It's remembered. |
| `smw` | [smw (snesrev C port)](https://github.com/snesrev/smw/releases) | one-click | established | Needs a one-time asset step with Python (extract_assets.bat), as its README explains. |
| `yoshis_island` | [SMW2 Recomp](https://github.com/mpolizel/SMW2Recomp/releases) | one-click | new, unreviewed | Pick your Yoshi's Island (USA) .sfc when asked. It builds once (a few minutes), then plays. |
| `sml` | [Super Mario Land Recomp](https://github.com/omegakatana92/Super-Mario-Land-Recomp/releases) | one-click | new, unreviewed | If it asks for a ROM, pick your Super Mario Land .gb. |
| `sml2` | [Six Golden Coins (sml2-rs)](https://github.com/patricksmill/sml2-rs/releases) | one-click | new, unreviewed | Settings > Game > Import ROM... and pick your .gb. It restarts by itself. |
| `sm64` | [sm64coopdx](https://github.com/coop-deluxe/sm64coopdx/releases) | one-click | established | First start asks for your US .z64. Pick the file MarioHub shows. |
| `sms` | [SMS Launcher (Sunshine PC port)](https://github.com/chasem-dev/sms-launcher/releases) | one-click | new, unreviewed | In the launcher: Download setup files, then Choose disc image and pick your GMSE01 disc. It builds once. |
| `nsmb_ds` | [NSMB DS VanillaPlus](https://github.com/xcoffeetommyx/NSMB-DS-VanillaPlus-Releases/releases) | one-click | new, unreviewed | The builder opens: browse for your .nds, press Build, then Play. After that MarioHub starts the built game directly. |
| `sm64ds` | [Super Mario 64 DS Recomp](https://github.com/mstan/supermario64dsrecomp/releases) | one-click | new, unreviewed | Nothing to do: MarioHub puts your .nds next to it. |
| `sm3dl` | [Super Mario 3D Land Recompiled](https://github.com/Okxmir/super-mario-3d-land-recompiled/releases) | one-click | new, unreviewed | MarioHub runs its build with your .3ds once (it downloads its own tools, takes a while), then plays. |
| `nsmb_wii` | [NSMBWiicompiled](https://github.com/ral1009/NSMBWiicompiled/releases) | one-click | new, unreviewed | The setup window asks for your disc image once, then Play. |
| `nsmb_wii` | [NSMB Wii Recompilation](https://github.com/WitherBlitz/NSMB-Wii-Recompilation/releases) | one-click | new, unreviewed | Needs the game extracted with Dolphin (Extract Entire Disc); first start asks for that folder. |
| `smg` | [Nebula](https://github.com/keepvaibin/nebula/releases) | opens its setup | new, unreviewed | MarioHub opens Nebula's setup: choose your disc image and Install, then Browse... to Nebula.exe. |
| `nsmbu` | [NSMBU Recomp](https://github.com/nsmbu-recomp/nsmbu-recomp/releases) | one-click | new, unreviewed | First start opens its installer: pick your .wua, or .wud/.wux plus keys. Takes a few minutes once. |
| `smo` | [Super Odyssey PC Recomp](https://github.com/Simon3Sarkis/super-odyssey-pc-recomp/releases) | one-click | new, unreviewed | Choose the folder with the exefs and romfs of your own game (1.0.0, or 1.4.1 with the update applied). |
| `smo` | [OdysseyRecomp](https://github.com/rwwo8/OdysseyRecomp/releases) | one-click | new, unreviewed | Choose the folder with the exefs and romfs of your own game (1.0.0, no updates). |
| `smb_wonder` | [SuperWonders](https://github.com/vfjoo888/SuperWonders/releases) | one-click | new, unreviewed | Run Start WonderBuilder.cmd, pick your ExeFS and RomFS folders and an output folder, Build, then Browse... to wonder.exe. |
| `sm3dw_bf` | [Super3D](https://github.com/vfjoo888/Super3D/releases) | one-click | new, unreviewed | Its launcher prepares the game from your ExeFS and RomFS folders. |

### Template tokens

`{rom}` `{rom_dir}` `{rom_name}` `{game_id}` `{game_dir}` `{save_dir}` `{keys}` `{keys_dir}` `{exe}` `{exe_dir}` `{core}` `{mod_folder}` `{base}`

In the app, arguments are one line of text: separate them with spaces and put double quotes around an argument that contains spaces (backslashes are kept as-is, so Windows paths work). In the manifest, write templates as **JSON arrays** (each element is one argument). Paths can be relative to the MarioHub folder and can use `%APPDATA%`-style variables.

---

## 7. Linking your own dumps (BYOF)

- **Drag & drop** a file onto a card, or use **Link Game File** / **Re-link File**.
- MarioHub checks the extension (`accepted_extensions`). For a `.zip`, it extracts the single matching ROM inside.
- It computes **SHA-256 on a background thread** with a live progress bar, so the UI never freezes, even on 15 GB Switch dumps. You can cancel.
- **Hash verification:** every `expected_sha256` ships **empty**. With no reference hash, MarioHub records your dump's hash but can't verify it ("No reference hash"). For strict checking, put one hash or a list of hashes in `expected_sha256` (from your own known-good dump or a DAT you trust). A mismatch is rejected unless **Bypass hash check** is on, per game in the drawer or globally in Settings. Use bypass for patched, translated or alternate-revision dumps.
- **Storage** (Settings → *How to store linked files*): **Auto** copies files under 1 GB into `user_files\<game_id>\`. Bigger disc images are hardlinked when they're on the same drive, otherwise referenced in place. Wii U loose title folders (link the `code\*.rpx`) are always referenced in place, so keep that folder where it is.
- **Switch titles** then ask for **`prod.keys` dumped from your own console**. It's copied to `user_files\<game_id>\keys\`. You can also drop a `.keys` file on the card.
- **Custom covers:** put `cover.png` / `.jpg` / `.webp` in `user_files\<game_id>\`. Otherwise MarioHub draws an original abstract placeholder cover.

---

## 8. Controls

| Action | Keyboard | Gamepad (XInput) |
|---|---|---|
| Move | Arrow keys / WASD | D-pad / left stick |
| Open game / confirm | Enter / Space | A |
| Back / close | Esc / Backspace | B |
| Link file | L | X |
| Cycle mode (Auto → Native → Emulator) | M | Y |
| Play | P | Back/View |
| Previous / next era tab | Q / E | LB / RB |
| Search | / | n/a |
| Settings | O (S on the grid) | Start |

---

## 9. Manifest reference (`manifest\games_manifest.json`)

```jsonc
{
  "id": "smw",                          // folder name under user_files\
  "title": "Super Mario World",
  "platform": "SNES",
  "era_group": "2d_classics",           // 2d_classics | n64_gc | ds_3ds | wii_wiiu | switch
  "release_year": 1990,
  "accepted_extensions": [".sfc", ".smc"],
  "expected_sha256": "",                // "" | "hash" | ["hash1", "hash2"]
  "requires_prod_keys": false,
  "native_port": {
    "status": "community",              // community | placeholder
    "project_hint": "…",
    "executable_path": "native_ports/smw/smw.exe",
    "build_tool_path": "",
    "build_args_template": [],
    "launch_args_template": ["{rom}"],
    "mod_folder": "native_ports/smw/mods",
    "working_dir": "",                  // optional, defaults to the exe's folder
    "keys_install_dir": "",             // optional
    "notes": "…"
  },
  "emulator_fallback": {
    "runner_type": "retroarch",
    "executable_path": "emulators/RetroArch/retroarch.exe",
    "core_path": "emulators/RetroArch/cores/snes9x_libretro.dll",
    "args_template": ["-L", "{core}", "{rom}", "-f"],
    "keys_install_dir": "",             // optional (Switch emulators)
    "notes": "…"
  },
  "notes": ""
}
```

Run `python main.py --check` to validate the manifest and see which data folder is in use. To reset to the defaults, run `python tools\generate_manifest.py --force`.

---

## 10. Development

```bat
python -m pip install -r requirements.txt
python main.py --debug                         :: WebView2 dev tools
python -m unittest discover -s tests -v        :: 33 tests, no game data needed
python -m http.server 8000                     :: then open http://localhost:8000/ui/index.html?mock=1
```

The mock backend starts with nothing configured, so the welcome wizard shows; *Browse…* pretends a file was picked.

The tests use random bytes as fake "dumps" and fake key files. The suite also checks that the project folder contains no ROM, disc-image, key or BIOS file types.

---

## 11. Legal

MarioHub is an unofficial fan-made launcher. It isn't affiliated with or endorsed by Nintendo. Game titles are named only to identify which of your files goes where. MarioHub contains no Nintendo code, artwork or assets, and the placeholder covers are generated abstract designs. Only use dumps, keys and firmware you made from hardware and software you own, as the laws where you live allow.


---

MarioHub is a fan-made launcher. It is not affiliated with or endorsed by Nintendo. "Mario" and game titles are trademarks of their owners and are used only to name the games the launcher supports.

## License

MarioHub's own code is released under the [MIT License](LICENSE). It covers the launcher only, not any game, emulator, port or file you use with it.
