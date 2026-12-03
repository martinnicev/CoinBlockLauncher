# CoinBlock Launcher reference

Everything beyond the quick start: the Emulators & Ports screen, how a game picks native or emulator, the native port list, linking dumps, controls and the manifest format. Back to the [README](../README.md).

## 1. Emulators & Ports screen

| Runner | Systems | What to pick |
|---|---|---|
| RetroArch | NES, Famicom Disk System, SNES, Game Boy, N64 | `retroarch.exe`, plus one core `.dll` per system: `mesen_libretro.dll`, `snes9x_libretro.dll`, `gambatte_libretro.dll`, `mupen64plus_next_libretro.dll`. Cores inside RetroArch's own `cores\` folder are found automatically. |
| Dolphin | GameCube, Wii | `Dolphin.exe` |
| Cemu | Wii U | `Cemu.exe` |
| melonDS | DS | `melonDS.exe` |
| Azahar (Citra family) | 3DS | `azahar.exe` (older builds: `citra-qt.exe`) |
| Switch emulator (Ryujinx family) | Switch | `Ryujinx.exe`. Another Switch emulator works too: pick its exe and adjust its launch arguments. |

Each row shows **Found** / **Not set** / **Missing** (a file you picked was moved), with **Browse…** and **Clear**. *Advanced: launch arguments* lets you change the command line with **Save** / **Reset** (the manifest default is shown underneath).

**Auto-detect** looks a few folders deep in `emulators\` and `native_ports\` next to CoinBlock Launcher, plus a few usual install folders (for example `%ProgramFiles%\Dolphin-x64`, `C:\RetroArch-Win64`, Steam's RetroArch). It only fills in what isn't found yet and never replaces something you picked. For native ports it takes `native_ports\<game_id>\` when exactly one `.exe` is in there.

### One-click install, or "already have the tools?"

Every emulator row has **Install**: CoinBlock Launcher downloads the project's official Windows build (newest GitHub release where the project uses GitHub, otherwise the pinned official URL) into `emulators\<name>\`, unpacks it, creates the portable-mode file/folder the project documents, and sets the path. RetroArch's Install also adds the four cores; each core also has **Install core**. Already have them? Use **Auto-detect** or **Already have it? Browse…**.

`.7z`/`.rar` downloads (RetroArch, Dolphin, one 3DS port) are unpacked with 7-Zip if installed, otherwise Windows' own `tar.exe`. If neither can, CoinBlock Launcher says so and the **Download page** button is the fallback.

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

Each emulator row (and each game's page) shows what that emulator still needs from **your own console**, marked Needed / Recommended / Optional / Added. CoinBlock Launcher works out "Needed" from the dumps you linked, so you only see what matters for you:

| Emulator | Item | When it's needed | What CoinBlock Launcher does |
|---|---|---|---|
| RetroArch | `disksys.rom` (FDS BIOS) | Only for `.fds` Lost Levels dumps | **Add file…** checks the size (8,192 bytes) and copies it to RetroArch's `system\` folder |
| Cemu | `keys.txt` | Only for encrypted `.wud`/`.wux` dumps | **Add file…** checks it holds 32-character keys and copies it to Cemu's data folder (`portable\` when present) |
| Ryujinx family | `prod.keys` | Every Switch game | **Add file…** links it to all five Switch games at once and copies it to the emulator's `system\` folder |
| Ryujinx family | Firmware | Recommended | **Open emulator**, then Install Firmware from its menu |
| melonDS | DS BIOS & firmware | Optional (built-in replacements) | Steps only |
| Dolphin, Azahar | — | Nothing extra | — |

Missing "Needed" items also show in the bar above the library with an **Add** button.

### Controller & fullscreen

- **RetroArch**: after Install (or **Set up controller**), CoinBlock Launcher sets `video_fullscreen` and `input_autodetect_enable` in `retroarch.cfg`, keeping all other settings. RetroArch then maps most pads from its own profiles.
- **Dolphin** (portable installs only; other installs show the steps instead): writes a GameCube pad and a Wii Remote + Nunchuk layout for an Xbox-style controller (player 1). Wii: A = A, RT = B, B = shake/spin, X/Y = 1/2, left stick = Nunchuk, LB/LT = C/Z, right stick = pointer. An existing layout is kept unless you press **Set up controller**.
- **Cemu, melonDS, Azahar, Ryujinx**: their controller files are tied to one device, so the row shows a short in-emulator setup with an **Open emulator** button.

Files CoinBlock Launcher changes are backed up first as `<name>.coinblock.bak`.

### Off-brand controllers (USB N64 pads and the like)

Cheap DirectInput pads show up in Windows but most ports ignore them, because SDL (which most ports and recomps use for input) has no mapping for them. **Settings → Controllers → Map** fixes that without installing anything:

1. Press each button when CoinBlock Launcher asks (Enter skips a button your pad doesn't have), then push the stick right and up.
2. The mapping is saved in `state.json` under the pad's SDL GUID.
3. Every game CoinBlock Launcher starts gets it in `SDL_GAMECONTROLLERCONFIG`, so the pad shows up as a normal controller.

No driver, no virtual pad and no admin rights, so it also works on locked-down PCs (school, library). N64 layout: A → A, B → X, Z → left trigger, L/R → shoulders, C buttons → right stick, stick → left stick. Limit: games that only read XInput (Xbox) pads won't see the mapping.

CoinBlock Launcher never downloads games, BIOS, firmware or keys. Only these hosts are allowed: github.com, api.github.com, objects.githubusercontent.com, release-assets.githubusercontent.com, buildbot.libretro.com, dl.dolphin-emu.org, git.ryujinx.app.

**Where choices are stored:** `user_files\_coinblock\state.json`. The manifest is never changed. When launching, CoinBlock Launcher uses, in order: the path you picked (any folder, any drive) → the manifest's default path next to the exe → *not configured*. Picks inside the CoinBlock Launcher folder are saved relative to it, so the whole folder can move to another drive.

---

## 2. How a game runs: Native-First + Emulator Fallback

For each title CoinBlock Launcher works out a **mode**:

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

While a game runs, CoinBlock Launcher hides itself. When the game exits it comes back and takes focus again. Each run's output is saved to `user_files\_coinblock\logs\<game_id>.log`.

---

## 3. Emulators (fallback): defaults and notes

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
- **Switch:** CoinBlock Launcher copies your linked `prod.keys` to where the emulator reads it before launch. If the Ryujinx you picked has a `portable\` folder next to it, that's `portable\system\`; otherwise `%APPDATA%\Ryujinx\system\`. For another Switch emulator, pick its exe and set its launch arguments under *Advanced*.
- The defaults are reasonable starting points. Emulator command lines change between versions, so check your emulator's docs if a launch fails. The exact command CoinBlock Launcher ran is the first line of the game's log.

---

## 4. Native ports & static recompilations (primary)

Each manifest entry has a `native_port` block with a **`status`**:

- **`community`**: a well-known open-source PC port that you build or obtain yourself:
  - **Super Mario 64**: the *sm64coopdx / sm64ex* family of ports built from the decompilation. These extract assets from **your** US `.z64`.
  - **Super Mario World**: an open-source reverse-engineered C port (for example snesrev's `smw`) that reads **your** `smw.sfc`.
- **`placeholder`**: a configurable slot. Names like *nesrecomp*, *NSMB Wii recomp*, *super-odyssey-pc-recomp*, *SwitchRecomp* or *SuperWonders* appear in `project_hint` **only as hints. CoinBlock Launcher does not claim these projects exist, are finished, or are legal where you live.** If you have a port or recomp, point the slot at it. If not, the title runs through its emulator.

To add a port (all from inside the app):

1. Open the game and go to **Native port / recomp**.
2. **Executable → Browse…** and pick the port's `.exe` (any folder). Or copy it into `native_ports\<game_id>\` and press **Auto-detect** in Emulators & Ports.
3. Adjust **Launch arguments** if the port needs them (default `{rom}`), then **Save**. **Reset** goes back to the manifest defaults.
4. **Optional setup / recompile step:** if the port is built or prepared from your dump (asset extraction, static recompilation), pick its **Build / setup tool** (`.exe`, `.bat` or `.cmd`) and set **Build arguments**, e.g. `--input {rom} --keys {keys} --out {exe_dir}`.

   After you link a dump, CoinBlock Launcher runs this step in the background and streams its output live into the drawer's log. The card shows **SETUP** until the executable exists, then **READY**. You can also run it with **Run native setup**.
5. Mods go in `native_ports\<game_id>\mods`. **Open Mods folder** opens it.

Advanced users can still set defaults in the manifest (`native_port.executable_path`, `launch_args_template`, `build_tool_path`, `build_args_template`); anything picked in the app takes priority.

### Known native ports (pinned 2026-11-29; Paper Mario ports 2026-11-30)

Native is the main way to play. Each game's **Native port / recomp** section lists every port with **Install** and **Release page**. All need a dump of your own game. The first-start steps come from each project's README.

**How one-click port installs stay safe**

- **Pinned releases.** Every port is pinned to one release file and its SHA-256 (`PORT_PINS` in `coinblock/catalog.py`). CoinBlock Launcher downloads exactly that file and deletes it, without unpacking or running anything, if the checksum doesn't match. A newer release is only used once its pin is updated (`python tools/update_pins.py` lists what changed).
- **Unreviewed ports are opt-in.** **Install everything** and **Set them up** use established ports and emulators unless you tick *Also use new fan-made PC versions* or say yes when asked.
- **See who made it first.** Installing a **"new, unreviewed"** port by hand takes a second press. The first press shows the project's age, its stars and a warning when it's under 30 days old or has fewer than 10 stars.

No playable PC port was found for SMB2 (USA), Super Mario Galaxy 2, Super Mario 3D World (Wii U), Super Mario All-Stars + Super Mario World, New Super Luigi U, New Super Mario Bros. U Deluxe, Super Mario 3D All-Stars, Super Paper Mario, Paper Mario: Sticker Star, Color Splash, The Origami King or the Switch Thousand-Year Door; those use the emulator.

**Dump regions.** Many ports read only one release of the game (most need the USA one). The *Reads this dump* column comes from each project's README and is shown on the port in the app. CoinBlock Launcher reads the region from the dump's file name (No-Intro / Redump tags like `(USA)`, or a GameCube/Wii disc ID like `GMSE01`). When it doesn't match, the game page and *Find my games* say so, **Set them up** doesn't install that port, and the game plays with the emulator, unless you pick *PC version* yourself. A file name with no region tag can't be checked; the game page says that too.

**Getting the game into the port.** Before a port starts, CoinBlock Launcher puts your linked dump next to its exe: under the fixed name the port looks for when it has one, otherwise under the dump's own name, since a port's file picker opens in its own folder. It's a hardlink when the drive allows it, otherwise a copy (disc images over 512 MB on another drive are left where they are). If the port asks for the file, CoinBlock Launcher has also copied its full path to the clipboard: press Ctrl+V in the file box. The Switch ports need your game's ExeFS and RomFS folders, not the `.nsp`, so CoinBlock Launcher also installs Ryujinx as their backup.

| Game | Project | Install | Status | Reads this dump | First start |
|---|---|---|---|---|---|
| `smb1` | [Super Mario Bros. NES Recomp](https://github.com/mstan/SuperMarioBrosNESRecomp/releases) | one-click | new, unreviewed | any region | First start asks for your Super Mario Bros. (World) .nes. Pick the file CoinBlock Launcher shows; it's remembered. |
| `smb1` | [SMB-Vanilla (C decomp)](https://github.com/nukep/SMB-Vanilla/releases) | one-click | new, unreviewed | not stated | Nothing to do: CoinBlock Launcher hands it your .nes. |
| `smas` | [Super Mario All-Stars PC Port](https://github.com/Darhkfox/SuperMarioAllStars/releases) | one-click | new, unreviewed | USA | Nothing to do: CoinBlock Launcher puts your .sfc next to it. Pick a game on its launcher. |
| `smb_lost_levels` | [SMB2 Japan FDS Recomp](https://github.com/mstan/SuperMarioBros2JapanFDSRecomp/releases) | one-click | new, unreviewed | Japan | In its launcher pick your .fds disk image, then Settings > System > Select BIOS... and pick your disksys.rom. |
| `smb3` | [Mushroom Recompiled](https://github.com/gorigamia/mushroomrecompiled/releases) | one-click | new, unreviewed | USA | Press Select ROM and pick your .nes. It's remembered. |
| `smw` | [Super Mario World Recomp](https://github.com/mstan/SuperMarioWorldRecomp/releases) | one-click | new, unreviewed | USA | First start opens a file picker: pick your Super Mario World (USA) .sfc/.smc. It's remembered. |
| `smw` | [smw (snesrev C port)](https://github.com/snesrev/smw/releases) | one-click | established | USA | Needs a one-time asset step with Python (extract_assets.bat), as its README explains. |
| `yoshis_island` | [SMW2 Recomp](https://github.com/mpolizel/SMW2Recomp/releases) | one-click | new, unreviewed | USA | Pick your Yoshi's Island (USA) .sfc when asked. It builds once (a few minutes), then plays. |
| `sml` | [Super Mario Land Recomp](https://github.com/omegakatana92/Super-Mario-Land-Recomp/releases) | one-click | new, unreviewed | not stated | If it asks for a ROM, pick your Super Mario Land .gb. |
| `sml2` | [Six Golden Coins (sml2-rs)](https://github.com/patricksmill/sml2-rs/releases) | one-click | new, unreviewed | not stated | Settings > Game > Import ROM... and pick your .gb. It restarts by itself. |
| `sm64` | [sm64coopdx](https://github.com/coop-deluxe/sm64coopdx/releases) | one-click | established | USA | First start asks for your US .z64. Pick the file CoinBlock Launcher shows. |
| `sms` | [SMS Launcher (Sunshine PC port)](https://github.com/chasem-dev/sms-launcher/releases) | one-click | new, unreviewed | USA | In the launcher: Download setup files, then Choose disc image and pick your GMSE01 disc. It builds once. |
| `nsmb_ds` | [NSMB DS VanillaPlus](https://github.com/xcoffeetommyx/NSMB-DS-VanillaPlus-Releases/releases) | one-click | new, unreviewed | USA | The builder opens: browse for your .nds, press Build, then Play. After that CoinBlock Launcher starts the built game directly. |
| `sm64ds` | [Super Mario 64 DS Recomp](https://github.com/mstan/supermario64dsrecomp/releases) | one-click | new, unreviewed | Europe | Nothing to do: CoinBlock Launcher puts your .nds next to it. |
| `sm3dl` | [Super Mario 3D Land Recompiled](https://github.com/Okxmir/super-mario-3d-land-recompiled/releases) | one-click | new, unreviewed | Europe | CoinBlock Launcher runs its build with your .3ds once (it downloads its own tools, takes a while), then plays. |
| `nsmb_wii` | [NSMBWiicompiled](https://github.com/ral1009/NSMBWiicompiled/releases) | one-click | new, unreviewed | USA or Europe | The setup window asks for your disc image once, then Play. |
| `nsmb_wii` | [NSMB Wii Recompilation](https://github.com/WitherBlitz/NSMB-Wii-Recompilation/releases) | one-click | new, unreviewed | not stated | Needs the game extracted with Dolphin (Extract Entire Disc); first start asks for that folder. |
| `smg` | [Nebula](https://github.com/keepvaibin/nebula/releases) | opens its setup | new, unreviewed | not stated | CoinBlock Launcher opens Nebula's setup: choose your disc image and Install, then Browse... to Nebula.exe. |
| `nsmbu` | [NSMBU Recomp](https://github.com/nsmbu-recomp/nsmbu-recomp/releases) | one-click | new, unreviewed | not stated | First start opens its installer: pick your .wua, or .wud/.wux plus keys. Takes a few minutes once. |
| `smo` | [Super Odyssey PC Recomp](https://github.com/Simon3Sarkis/super-odyssey-pc-recomp/releases) | one-click | new, unreviewed | not stated | Choose the folder with the exefs and romfs of your own game (1.0.0, or 1.4.1 with the update applied). |
| `smo` | [OdysseyRecomp](https://github.com/rwwo8/OdysseyRecomp/releases) | one-click | new, unreviewed | not stated | Choose the folder with the exefs and romfs of your own game (1.0.0, no updates). |
| `smb_wonder` | [SuperWonders](https://github.com/vfjoo888/SuperWonders/releases) | one-click | new, unreviewed | not stated | Run Start WonderBuilder.cmd, pick your ExeFS and RomFS folders and an output folder, Build, then Browse... to wonder.exe. |
| `sm3dw_bf` | [Super3D](https://github.com/vfjoo888/Super3D/releases) | one-click | new, unreviewed | not stated | Its launcher prepares the game from your ExeFS and RomFS folders. |
| `paper_mario` | [PaperBoat (Harbour Masters)](https://github.com/HarbourMasters/PaperBoat/releases) | one-click | established | USA | First start asks for your US .z64. Pick the file CoinBlock Launcher shows; it extracts the assets once. |
| `ttyd` | [Paper Cut](https://github.com/LLCOOLT/paper-cut/releases) | one-click | new, unreviewed | Japan or USA or Europe | Add your disc image to its library (Add game), pick it and play. |

### Template tokens

`{rom}` `{rom_dir}` `{rom_name}` `{game_id}` `{game_dir}` `{save_dir}` `{keys}` `{keys_dir}` `{exe}` `{exe_dir}` `{core}` `{mod_folder}` `{base}`

In the app, arguments are one line of text: separate them with spaces and put double quotes around an argument that contains spaces (backslashes are kept as-is, so Windows paths work). In the manifest, write templates as **JSON arrays** (each element is one argument). Paths can be relative to the CoinBlock Launcher folder and can use `%APPDATA%`-style variables.

---

## 5. Linking your own dumps (BYOF)

- **Drag & drop** a file onto a card, or use **Link Game File** / **Re-link File**.
- CoinBlock Launcher checks the extension (`accepted_extensions`). For a `.zip`, it extracts the single matching ROM inside.
- It computes **SHA-256 on a background thread** with a live progress bar, so the UI never freezes, even on 15 GB Switch dumps. You can cancel.
- **Hash verification:** every `expected_sha256` ships **empty**. With no reference hash, CoinBlock Launcher records your dump's hash but can't verify it ("No reference hash"). For strict checking, put one hash or a list of hashes in `expected_sha256` (from your own known-good dump or a DAT you trust). A mismatch is rejected unless **Bypass hash check** is on, per game in the drawer or globally in Settings. Use bypass for patched, translated or alternate-revision dumps.
- **Storage** (Settings → *How to store linked files*): **Auto** copies files under 1 GB into `user_files\<game_id>\`. Bigger disc images are hardlinked when they're on the same drive, otherwise referenced in place. Wii U loose title folders (link the `code\*.rpx`) are always referenced in place, so keep that folder where it is.
- **Switch titles** then ask for **`prod.keys` dumped from your own console**. It's copied to `user_files\<game_id>\keys\`. You can also drop a `.keys` file on the card.
- **Custom covers:** put `cover.png` / `.jpg` / `.webp` in `user_files\<game_id>\`. Otherwise CoinBlock Launcher draws an original abstract placeholder cover.

---

## 6. Controls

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

## 6b. Box art, filters and series

- **Covers** download once in the background from the [libretro-thumbnails](https://github.com/libretro-thumbnails) project (the thumbnails RetroArch shows), using the No-Intro / Redump names in each game's `cover_art`. They're scaled down and kept in `user_files\_coinblock\covers\`. Switch games have no libretro set, so they use the cover file from the game's English Wikipedia article (`upload.wikimedia.org/wikipedia/en/`; NSMBU Deluxe and the 2024 Thousand-Year Door use the original's art, since Wikipedia has none of their own). Only those two places are contacted, only PNG or JPEG data is accepted, and a game with no cover is retried after a week. Your own `user_files\<game>\cover.png` always wins. **Settings → Download covers** turns it off; **Get again** retries every game.
- **Filters** sit under the era tabs: *All / Installed / Ready to play / Not installed*, *All series / Super Mario / Paper Mario* and a console list with counts. They're remembered between starts. Keys: `I` cycles installed, `C` cycles console, `Esc` clears; on a pad LT and RT.
- **Emulators only.** The quick start asks *PC versions where possible* or *Emulators only*. The second skips every port and installs just the emulators the games need. It's the same as turning off **Settings → Prefer PC versions**, and any game can still be switched on its page.

## 6c. Look: Underground, Overworld and the ? blocks

Two themes, **Underground** (dark: brown bricks lit by gold) and **Overworld** (light: sky and brick), both in coin-block gold (#F8B800 to #E89C00) with a dark brown outline. Body text is at least 4.5:1 against its background in both; `tools/ui_e2e.py` checks it.

Every game you haven't linked shows a **? block in its own era's style**, drawn with CSS/SVG (no sprites or images from any game):

| Style | Games | Idle animation |
|---|---|---|
| Flat 8-bit, square corner rivets | NES / FDS (SMB, Lost Levels, SMB2, SMB3, All-Stars) | the ? flashes light to dark, stepped at 8 fps |
| 16-bit shaded, round rivets | SNES (Super Mario World, Yoshi's Island, All-Stars + SMW) | the ? turns edge-on and shimmers, 12 fps |
| Four-green palette | Game Boy (Super Mario Land 1 and 2) | flashes at 8 fps |
| 3D bevel with a lit face | N64 / GameCube (Super Mario 64, Sunshine) | smooth float and a glint |
| Glossy and rounded | DS, 3DS, Wii, Wii U | smooth glint |
| Modern, chunky outline | Switch | smooth bob and a shine |
| Papercraft: flat, white cut edge, drop shadow | every Paper Mario | smooth flutter |

Pointing at a card (or moving to it with the keyboard or a pad) bumps its block once, stepped for the old eras; Paper Mario blocks flip. With Windows' *Show animations* off (`prefers-reduced-motion`), the blocks and coins hold still.

## 6d. Version numbers

Versions are dates: `2026.12.03`, and a second release on the same day is `2026.12.03.1`. The old MarioHub 1.x releases count as older than any date version. See the [changelog](../CHANGELOG.md).

## 6e. Zip or installer, and where your data lives

| | Portable zip (`CoinBlockLauncher.zip`) | Installer (`CoinBlockLauncher-Setup.exe`) |
|---|---|---|
| App | the folder you unzipped it into | `%LOCALAPPDATA%\Programs\CoinBlock Launcher` (your user only, no admin rights) |
| Your data (`manifest\`, `emulators\`, `native_ports\`, `user_files\`) | next to `CoinBlockLauncher.exe` | `%LOCALAPPDATA%\CoinBlock Launcher` |
| Remove it | delete the folder | Windows Settings → Apps. It asks before deleting your data (No keeps it) |

The installed copy knows it is installed from the `CoinBlockLauncher.installed` file next to its exe. `COINBLOCK_HOME` still overrides the data folder for both. `CoinBlockLauncher.exe --check` prints the mode and the data folder.

## 6f. Updates

On start CoinBlock Launcher asks GitHub for the latest release (**Settings → Check for updates on start**, or **Check now**). Offline or rate-limited checks stay quiet and try again next start. When a newer version is out, a banner shows **What's new** and **Update now**:

1. **Update now** downloads `SHA256SUMS.txt` and then `CoinBlockLauncher.zip` (portable) or `CoinBlockLauncher-Setup.exe` (installed) from GitHub only, while you keep using the app.
2. The download's SHA-256 must match its line in `SHA256SUMS.txt`. If it doesn't, the file is deleted unopened and nothing changes.
3. **Restart now** closes the app. A helper copy waits for it to exit, moves the old app files into `_previous_version\`, copies the new ones in and opens CoinBlock Launcher again. Only names in the download are replaced: `manifest\`, `emulators\`, `native_ports\` and `user_files\` are never touched. The installed copy runs the new setup silently instead.
4. If anything fails, the old files are put back and the next start says so. To go back by hand, copy the files from `_previous_version\` over the new ones.

A local build (`build_exe.bat folder`) or running from source can't update itself; the banner links the release page instead.

## 6g. Logs, crash notes and Copy diagnostics

CoinBlock Launcher's own log is `user_files\logs\coinblock.log` (about 1 MB, three older copies kept). Python errors and errors in the window are written there. If the app didn't close normally last time, the next start shows a bar offering **Copy diagnostics**; it's also in Settings, next to **Open logs folder**. The text holds the version, install mode, Windows version, controllers, the emulators and ports found and the last 200 log lines, with your user folder replaced by `%USERPROFILE%`. It only goes to your clipboard. Game and setup output stays in `user_files\_coinblock\logs\`.

## 6h. Reviewed and unreviewed ports

Every PC port shows **Reviewed** (a long-standing, widely used project) or **Community build, not reviewed**. The first time you install an unreviewed one, a dialog shows the project's age and stars and asks you to tick *I understand* (once per port; *Set them up* asks once for the whole batch). **Settings → Hide unreviewed community ports** hides them and blocks their install.

## 7. Manifest reference (`manifest\games_manifest.json`)

```jsonc
{
  "id": "smw",                          // folder name under user_files\
  "title": "Super Mario World",
  "platform": "SNES",
  "era_group": "2d_classics",           // 2d_classics | n64_gc | ds_3ds | wii_wiiu | switch
  "series": "mario",                    // optional: mario | paper_mario (missing = mario)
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
  "cover_art": {                        // optional: where Download covers looks (null = drawn cover)
    "source": "libretro-thumbnails",
    "system": "Nintendo_-_Super_Nintendo_Entertainment_System",
    "names": ["Super Mario World (USA)"]  // Named_Boxarts file names, tried in order
  },
  "notes": ""
}
```

**Updating CoinBlock Launcher keeps your manifest.** When a new version adds games (1.8 added the seven Paper Mario games), they're inserted into your existing `games_manifest.json` on first start, next to where they belong, and new optional keys like `series` and `cover_art` are filled in only where your entries don't have them. Nothing you edited changes, a game you deleted isn't brought back (`_meta.known_ids` remembers what was offered), and the file before the update is kept as `games_manifest.before-update.json`. A manifest with errors is left alone.

Run `python main.py --check` to validate the manifest and see which data folder is in use. To reset to the defaults, run `python tools\generate_manifest.py --force`.

---
