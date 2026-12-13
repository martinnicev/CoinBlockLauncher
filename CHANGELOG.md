# Changelog

Versions are dates (`YYYY.MM.DD`, Europe/Sofia time). A second release on the same day adds `.1`, the next `.2`.
Every release is built by GitHub Actions; downloads are on the [releases page](https://github.com/martinnicev/CoinBlockLauncher/releases).

## 2026.12.13

- The code signing policy now explains what the installer adds and how to uninstall it, next to the portable zip.

## 2026.12.03

- **Updates from inside the app.** On start CoinBlock Launcher asks GitHub whether a newer version is out (turn it off in Settings, or press *Check now*). *Update now* downloads it, checks its SHA-256 against the release's `SHA256SUMS.txt` and stops on any mismatch. *Restart now* swaps the app files and opens it again. Your games, settings, emulators and ports are never touched, and the previous version is kept in `_previous_version\` in case you need to go back.
- **Installer.** `CoinBlockLauncher-Setup.exe` installs for your Windows user only (no admin rights), with a Start menu entry and an optional desktop icon. The installed copy keeps its data in `%LOCALAPPDATA%\CoinBlock Launcher`. Uninstalling asks before deleting that data. The portable zip is still there and works as before.
- **The zip comes with its folders.** `emulators\`, `native_ports\` and `user_files\` are in the zip, each with a README, so you can see where things go before the first start.
- **Crash notes and Copy diagnostics.** CoinBlock Launcher keeps its own log in `user_files\logs\`. If it closed unexpectedly, the next start offers to copy diagnostics: version, Windows version, controllers, emulators found and the last 200 log lines, with your user folder replaced by `%USERPROFILE%`. Also in Settings.
- **Clearer warnings for community ports.** Every PC port shows *Reviewed* or *Community build, not reviewed*. Installing an unreviewed one asks once, with an "I understand" tick. Settings can hide unreviewed ports completely.
- Contributor basics: `CONTRIBUTING.md`, issue templates and this changelog.

## 2026.12.02

- Renamed from MarioHub to **CoinBlock Launcher** (repo, exe, zip and project page). An old MarioHub folder keeps working when you drop the new exe into it.
- Gold coin-block colours, and a ? block on every game you haven't linked, drawn in its era's style.
- Date-based version numbers.

## Earlier releases (MarioHub 1.x)

Released as MarioHub with 1.x numbers. On 2026-12-03 their tags were renamed to dates (same commits, same release pages). GitHub rebuilt their downloads from the same code, so their SHA-256 checksums and download counters changed.

| Version | Now tagged | Date | Highlights |
|---|---|---|---|
| 1.11.1 | `v2026.12.01.2` | 2026-12-01 | Off-brand pads show up in the Controllers window on Windows; the D-pad works in menus |
| 1.11.0 | `v2026.12.01.1` | 2026-12-01 | Switch covers from Wikipedia; downloads three at a time so games become playable sooner |
| 1.10.0 | `v2026.12.01` | 2026-12-01 | Emulators & Ports redesigned as a warp zone (two paths, tabs, *Use mine…* on every row) |
| 1.9.1 | `v2026.11.30.2` | 2026-11-30 | Readable labels in the Overworld theme and on Paper Mario pages |
| 1.9.0 | `v2026.11.30.1` | 2026-11-30 | Mario look: Underground and Overworld brick themes, block-style controls, game pages dressed like their game |
| 1.8.0 | `v2026.11.30` | 2026-11-30 | Paper Mario, box art, filters, region checks, emulators-only setup |
| 1.7.0 | `v2026.11.29.2` | 2026-11-29 | Off-brand controllers mapped once in Settings → Controllers; pinned, checksum-verified port installs; unreviewed ports opt-in |
| 1.6.1 | `v2026.11.29.1` | 2026-11-29 | First release built publicly by GitHub Actions, with checksums and signed provenance |
| 1.6.0 | `v2026.11.29` | 2026-11-29 | First public release |
