# Security and trust

CoinBlock Launcher is a small, open-source launcher, as a portable zip or a per-user installer. This page lists exactly what it does on your PC, so you can check it before you run it.

## Verify the download

Every release zip and installer is built by **GitHub Actions** from the code in this repo, on GitHub's own Windows machines. The full build log is public in the [Actions tab](https://github.com/martinnicev/CoinBlockLauncher/actions/workflows/build.yml).

1. **Checksum.** Each release has a `SHA256SUMS.txt` file. In PowerShell:
   ```powershell
   Get-FileHash CoinBlockLauncher.zip -Algorithm SHA256
   Get-FileHash CoinBlockLauncher-Setup.exe -Algorithm SHA256
   ```
   The hash must match the line in `SHA256SUMS.txt`.
2. **Build provenance (signed by GitHub).** The zip, the installer and the exe each have a signed attestation linking it to the exact commit and workflow run that built it. With the [GitHub CLI](https://cli.github.com/):
   ```powershell
   gh attestation verify CoinBlockLauncher.zip -R martinnicev/CoinBlockLauncher
   ```
   You can also see them on the repo's [Attestations page](https://github.com/martinnicev/CoinBlockLauncher/attestations).
3. **Or build it yourself.** Install Python 3.12, then double-click `build_exe.bat`. You get the same exe from the same code.

## What CoinBlock Launcher does

- **Portable zip.** Writes nothing to the registry. Everything it creates sits in the folder next to `CoinBlockLauncher.exe`. To remove it, delete that folder.
- **Installer.** `CoinBlockLauncher-Setup.exe` installs for your user only (no admin rights) into `%LOCALAPPDATA%\Programs\CoinBlock Launcher`, adds a Start menu entry and an uninstall entry, and keeps your data in `%LOCALAPPDATA%\CoinBlock Launcher`. The uninstaller asks before deleting that data.
- **Updates.** On start it asks `api.github.com` for this repo's latest release (Settings can turn that off). Nothing is downloaded until you press *Update now*; the download comes only from GitHub's release hosts, must match the release's `SHA256SUMS.txt`, and is deleted without being opened if it doesn't. The swap keeps the old version in `_previous_version\` and never touches `manifest\`, `emulators\`, `native_ports\` or `user_files\`.
- **Logs.** Its own log stays on your PC in `user_files\logs\`. *Copy diagnostics* only copies text to your clipboard, with your user folder replaced by `%USERPROFILE%`; nothing is sent anywhere.
- **No telemetry, no accounts, no ads.** It never sends data about you or your games anywhere. The update check sends only a normal web request with the app's version in the User-Agent.
- **Network.** Besides the update check, it goes online only when you press Install or Set them up. It then downloads official emulator and port builds from this fixed list of hosts (`ALLOWED_HOSTS` in `coinblock/catalog.py`):
  `github.com`, `api.github.com`, `objects.githubusercontent.com`, `release-assets.githubusercontent.com`, `buildbot.libretro.com`, `dl.dolphin-emu.org`, `git.ryujinx.app`, `aka.ms`, `download.visualstudio.microsoft.com`.
  Downloads from any other host are refused.
- **Pinned, checksum-verified ports.** Every native port CoinBlock Launcher installs in one click is pinned to one exact release file and its SHA-256 (`PORT_PINS` in `coinblock/catalog.py`). If the file on GitHub has changed, the checksum fails and CoinBlock Launcher deletes the download without unpacking or running it. Emulator downloads from GitHub are checked against GitHub's own published digest when it has one.
- **Unreviewed ports are opt-in.** Newer community ports CoinBlock Launcher hasn't reviewed are never installed by *Set them up* or *Install everything* unless you tick the box or say yes. Before you install one by hand, CoinBlock Launcher shows the project's age and stars and warns you about very new or little-known projects. A pinned checksum proves the file is the one we pinned, not that its code is safe.
- **Admin rights.** It never needs them, with one exception: when an emulator needs Microsoft's Visual C++ runtime, it runs Microsoft's official installer, and Windows shows its normal UAC prompt. You can say no.
- **Your game files.** It copies or hard-links the dumps you choose into `user_files\`. It never uploads them, and never downloads games, ROMs, BIOS, firmware or keys.
- **Hashing.** SHA-256 hashes are computed locally to check your dumps.

## "Windows protected your PC"

The exe is not code-signed (a certificate costs money every year). The first time you run it, SmartScreen may show this warning. Choose **More info → Run anyway**. The checksum and attestation above are how you confirm the file is genuine.

## Reporting a problem

If you find a security issue, open a [private security advisory](https://github.com/martinnicev/CoinBlockLauncher/security/advisories/new) instead of a public issue.
