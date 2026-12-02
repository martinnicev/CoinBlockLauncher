# Code signing policy

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

*(Applied for; releases are unsigned until the application is approved.)*

## What gets signed

Only `CoinBlockLauncher.exe`, built by [GitHub Actions](.github/workflows/build.yml) from the source in this repository. Emulators and ports that CoinBlock Launcher downloads are other projects' official builds and are never signed with this certificate.

## Team roles

- Committers and reviewers: [martinnicev](https://github.com/martinnicev)
- Approvers: [martinnicev](https://github.com/martinnicev)

Every signing request is approved by hand. Pull requests from anyone else are reviewed by a team member before merging. All team members use multi-factor authentication on GitHub and SignPath.

## Privacy policy

This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it.

CoinBlock Launcher has no telemetry, accounts or ads. It only connects to the internet when you ask it to install or update an emulator or port, and then only to a fixed list of official hosts (see [SECURITY.md](SECURITY.md)). Those hosts' own privacy policies apply to those downloads.

## System changes and uninstalling

CoinBlock Launcher is portable: no installer, no registry entries, nothing outside its own folder (plus emulator settings files it backs up first as `<name>.coinblock.bak` and tells you about). To uninstall, delete the CoinBlock Launcher folder.
