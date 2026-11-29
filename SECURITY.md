# Security and trust

MarioHub is a small, portable, open-source launcher. This page lists exactly what it does on your PC, so you can check it before you run it.

## Verify the download

Every release zip is built by **GitHub Actions** from the code in this repo, on GitHub's own Windows machines. The full build log is public in the [Actions tab](https://github.com/martinnicev/MarioHub/actions/workflows/build.yml).

1. **Checksum.** Each release has a `SHA256SUMS.txt` file. In PowerShell:
   ```powershell
   Get-FileHash MarioHub_Player.zip -Algorithm SHA256
   ```
   The hash must match the line in `SHA256SUMS.txt`.
2. **Build provenance (signed by GitHub).** Each zip and exe has a signed attestation linking it to the exact commit and workflow run that built it. With the [GitHub CLI](https://cli.github.com/):
   ```powershell
   gh attestation verify MarioHub_Player.zip -R martinnicev/MarioHub
   ```
   You can also see them on the repo's [Attestations page](https://github.com/martinnicev/MarioHub/attestations).
3. **Or build it yourself.** Install Python 3.12, then double-click `build_exe.bat`. You get the same exe from the same code.

## What MarioHub does

- **Portable.** It has no installer and writes nothing to the registry. Everything it creates sits in the folder next to `MarioHub.exe`. To remove it, delete that folder.
- **No telemetry, no accounts, no ads.** It never sends data about you or your games anywhere.
- **Network.** It goes online only when you press Install or Set them up. It then downloads official emulator and port builds from this fixed list of hosts (`ALLOWED_HOSTS` in `mariohub/catalog.py`):
  `github.com`, `api.github.com`, `objects.githubusercontent.com`, `release-assets.githubusercontent.com`, `buildbot.libretro.com`, `dl.dolphin-emu.org`, `git.ryujinx.app`, `aka.ms`, `download.visualstudio.microsoft.com`.
  Downloads from any other host are refused.
- **Pinned, checksum-verified ports.** Every native port MarioHub installs in one click is pinned to one exact release file and its SHA-256 (`PORT_PINS` in `mariohub/catalog.py`). If the file on GitHub has changed, the checksum fails and MarioHub deletes the download without unpacking or running it. Emulator downloads from GitHub are checked against GitHub's own published digest when it has one.
- **Unreviewed ports are opt-in.** Newer community ports MarioHub hasn't reviewed are never installed by *Set them up* or *Install everything* unless you tick the box or say yes. Before you install one by hand, MarioHub shows the project's age and stars and warns you about very new or little-known projects. A pinned checksum proves the file is the one we pinned, not that its code is safe.
- **Admin rights.** It never needs them, with one exception: when an emulator needs Microsoft's Visual C++ runtime, it runs Microsoft's official installer, and Windows shows its normal UAC prompt. You can say no.
- **Your game files.** It copies or hard-links the dumps you choose into `user_files\`. It never uploads them, and never downloads games, ROMs, BIOS, firmware or keys.
- **Hashing.** SHA-256 hashes are computed locally to check your dumps.

## "Windows protected your PC"

The exe is not code-signed (a certificate costs money every year). The first time you run it, SmartScreen may show this warning. Choose **More info → Run anyway**. The checksum and attestation above are how you confirm the file is genuine.

## Reporting a problem

If you find a security issue, open a [private security advisory](https://github.com/martinnicev/MarioHub/security/advisories/new) instead of a public issue.
