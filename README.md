# CoinBlock Launcher

Formerly MarioHub.

[![Build](https://github.com/martinnicev/CoinBlockLauncher/actions/workflows/build.yml/badge.svg)](https://github.com/martinnicev/CoinBlockLauncher/actions/workflows/build.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)

**[⬇ Download CoinBlock Launcher for Windows](https://github.com/martinnicev/CoinBlockLauncher/releases/latest)** · [Project page](https://martinnicev.github.io/CoinBlockLauncher/) · [Is it safe?](SECURITY.md)

> **Safe by design:** portable zip or a per-user installer (no admin rights), no telemetry, open source, built publicly by GitHub Actions with a signed build attestation and SHA-256 checksums. Every port it installs is pinned to one release and checksum-verified. [How to verify →](SECURITY.md) · [Code signing policy](CODE_SIGNING.md)

![CoinBlock Launcher: find your games, set them up, play](docs/img/tour.gif)

A Windows desktop launcher for the **mainline Mario platformers** and **every Paper Mario**. It runs a game through a **native PC port or static recompilation when you have one**, and falls back to a **configured emulator** when you don't.

**Bring Your Own Files (BYOF).** CoinBlock Launcher ships **no** ROMs, disc images, NSP/XCI files, BIOS, firmware, keys or game assets, and it never downloads any. You link dumps of games you own, made from your own hardware.

---

## Quick start (no Python needed)

Pick one download from the [latest release](https://github.com/martinnicev/CoinBlockLauncher/releases/latest). No Python, no editing JSON or folders.

- **`CoinBlockLauncher-Setup.exe`** (installer): installs for your Windows user only, no admin rights, Start menu entry, uninstall from Windows Settings. Your data lives in `%LOCALAPPDATA%\CoinBlock Launcher`; uninstalling asks before deleting it.
- **`CoinBlockLauncher.zip`** (portable): unzip it into a folder of its own that you can write to, for example `D:\Games\CoinBlockLauncher\`. Avoid `Program Files`. Everything stays in that folder, next to the exe.

1. **Start CoinBlock Launcher.**
2. **Press Find my games** and pick the folder with your own game files. That's the only choice you have to make.
3. **Untick anything you don't want, then press Set them up.** CoinBlock Launcher links the games and installs what each one needs: the native PC version where one exists, an emulator only where none does. Newer fan-made PC versions CoinBlock Launcher hasn't reviewed are only used if you tick the box for them. A single progress bar shows the downloads.
4. **Add anything from your own console** that it asks for (Switch `prod.keys`, Wii U `keys.txt`, FDS BIOS), then **Start playing**.

Already have emulators or ports? Use **I already have emulators or ports** on the first screen and pick their folder. Prefer full control? **Set it up myself** shows the manual steps, turns on advanced options and opens Emulators & Ports. Skipped the start screen? The library shows a **Find my games** banner until a game is linked.

Off-brand controller (like a USB N64 pad) not working in a game? **Settings → Controllers** maps it once, with no driver or admin rights needed, so it also works on school PCs.

The app starts in **simple mode**: file paths, launch arguments, hashes and data folders stay hidden. Turn on **Settings → Show advanced options** to see them.

Games, ports and emulators start without a black console window; their output goes to `user_files\_coinblock\logs\`.

**Updates:** when a new version is out, a banner offers **Update now**. It downloads the release, checks its SHA-256 and swaps the app files on restart; your games, settings, emulators and ports stay as they are. Turn the check off in Settings. **Something broke?** Settings → **Copy diagnostics** puts your version, Windows version and the last log lines on the clipboard (your user folder hidden) for an [issue](https://github.com/martinnicev/CoinBlockLauncher/issues/new/choose).

WebView2 comes with Windows 11. If the window stays blank, install the *Microsoft Edge WebView2 Runtime* from Microsoft.

CoinBlock Launcher downloads only official emulator and port builds from their own release pages. It ships **no** games, ROMs, BIOS, firmware or keys and never downloads any: those come from your own console.

---

## What it plays

33 games from NES to Switch: the 26 mainline platformers plus all 7 Paper Mario games. Where a native PC port or static recompilation exists (Super Mario 64, Super Mario World, Sunshine, Odyssey, Paper Mario, The Thousand-Year Door and more), CoinBlock Launcher can run that; everything else runs through RetroArch, Dolphin, Cemu, melonDS, Azahar or a Ryujinx-family emulator. Prefer emulators? Pick **Emulators only** when you set up (or turn off **Settings → Prefer PC versions**) and setup is one click too.

Each PC version shows which dump region it reads (many need the USA release). If your file is from another region, CoinBlock Launcher says so and plays that game with the emulator instead. When a PC version asks for your game on first start, CoinBlock Launcher has already put the file in its folder and copied its path, so you just paste it.

**Two themes**: *Underground* (dark, blue cave bricks) and *Overworld* (light, brown bricks and a blue sky), switched with the sun/moon button or `T`. Each game's page dresses like its game: Game Boy titles go four-shade green, Galaxy gets a starfield, Sunshine waves, Paper Mario a sheet of ruled paper, and the accent colour is picked from the game's own cover.

**Box art** downloads automatically from the [libretro thumbnail library](https://github.com/libretro-thumbnails) the first time you open CoinBlock Launcher (Switch games get theirs from Wikipedia; turn it off in Settings, or drop your own `cover.png` in `user_files\<game>\`). The library can be filtered by **installed / ready to play**, **console** and **series** (`I` / `C` keys, LT / RT on a pad). The full list of ports, what each needs on first start, and the emulator defaults are in the **[reference](docs/REFERENCE.md)**.

## More

- [Reference](docs/REFERENCE.md): Emulators & Ports screen, BIOS/keys checklist, controller setup, how native vs emulator is chosen, linking dumps, controls, manifest format.
- [Is it safe?](SECURITY.md): what CoinBlock Launcher does on your PC and how to verify a download.
- [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

---

## For developers

```
python -m pip install -r requirements.txt
python main.py --debug                         :: WebView2 dev tools
python -m unittest discover -s tests -v        :: no game data needed
python tools/ui_e2e.py                         :: headless UI check (pip install playwright)
python tools/controller_e2e/wizard_e2e.py      :: controller wizard against a virtual SDL pad
python -m http.server 8000                     :: then open http://localhost:8000/ui/index.html?mock=1
```

Double-click **`build_exe.bat`** to build `CoinBlockLauncher.exe` (Python 3.10–3.13, 64-bit), or `build_exe.bat folder` for a portable folder build. To check the native ports for newer releases, run `python tools/update_pins.py`. The installer is `packaging\CoinBlockLauncher.iss` (Inno Setup 6: `iscc /DAppVersion=2026.12.03 packaging\CoinBlockLauncher.iss` after building the exe); CI builds it for every release. See [CONTRIBUTING.md](CONTRIBUTING.md).

<details>
<summary>Source layout</summary>

```
CoinBlockLauncher\
├─ build_exe.bat             ← one-click build (bundles ui\ + the default manifest into the exe)
├─ run_from_source.bat
├─ main.py                   ← entry point (python main.py --check validates setup)
├─ requirements.txt
├─ coinblock\                ← Python core
│   ├─ paths.py              data folders next to the exe; bundled resources via sys._MEIPASS; first-run seeding
│   ├─ manifest.py           load + validate games_manifest.json
│   ├─ state.py              per-user state incl. picked emulators/cores/ports (atomic JSON writes)
│   ├─ runners.py            emulator/core/port picks: validation, resolution order, auto-detect
│   ├─ covers.py             automatic box art from libretro-thumbnails / Wikipedia (cached, never shipped)
│   ├─ hashing.py            chunked SHA-256 with progress + cancel
│   ├─ ingest.py             BYOF ingestion: ext check, zip, hash, copy/link, prod.keys
│   ├─ sysfiles.py           BIOS / keys / firmware checklist (checks + copies files the player picks)
│   ├─ autoconfig.py         controller + fullscreen setup (RetroArch, Dolphin), guided steps for the rest
│   ├─ controllers.py        off-brand pad wizard (pygame/SDL) + SDL_GAMECONTROLLERCONFIG for launched games
│   ├─ launcher.py           native-first mode logic, arg templates, processes, setup logs
│   ├─ updater.py            update check (CalVer), SHA-256-verified download, file swap + rollback
│   ├─ applog.py             app log, crash notes, Copy diagnostics (paths redacted)
│   └─ api.py                JS ⇄ Python bridge (pywebview)
├─ ui\                       ← HTML/CSS/JS dashboard, wizard and setup screen (bundled into the exe)
├─ manifest\games_manifest.json   ← game definitions + default paths/arguments (33 titles)
├─ native_ports\  emulators\  user_files\   ← user data (never inside the exe)
├─ packaging\              ← README.txt for the zip, version info, CoinBlockLauncher.iss (installer)
├─ tests\                   ← unit tests (python -m unittest discover -s tests)
└─ tools\
    ├─ generate_manifest.py  regenerate the default manifest (--force)
    ├─ update_pins.py        list newer port releases and their SHA-256 to review
    ├─ ui_e2e.py             headless UI check against the mock backend (Chromium)
    └─ mock_api.js           browser preview backend (dev only)
```

</details>

---

## Legal

CoinBlock Launcher is an unofficial fan-made launcher. It isn't affiliated with or endorsed by Nintendo. Game titles are named only to identify which of your files goes where. CoinBlock Launcher contains no Nintendo code, artwork or assets, and the placeholder covers are generated abstract designs. Only use dumps, keys and firmware you made from hardware and software you own, as the laws where you live allow.


---

CoinBlock Launcher is a fan-made launcher. It is not affiliated with or endorsed by Nintendo. "Mario" and game titles are trademarks of their owners and are used only to name the games the launcher supports.

## License

CoinBlock Launcher's own code is released under the [MIT License](LICENSE). It covers the launcher only, not any game, emulator, port or file you use with it.
