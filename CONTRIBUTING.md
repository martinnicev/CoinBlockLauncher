# Contributing to CoinBlock Launcher

Thanks for helping! Bug reports from real Windows PCs are the most useful thing you can send.

## Reporting a bug

1. In CoinBlock Launcher open **Settings → Copy diagnostics** (or press *Copy diagnostics* on the "closed unexpectedly" bar). It copies your version, Windows version, controllers, the emulators and ports it found and the last 200 log lines. Your user folder is replaced by `%USERPROFILE%`.
2. [Open a bug report](https://github.com/martinnicev/CoinBlockLauncher/issues/new/choose) and paste it in.
3. Say what you pressed, what you expected and what happened instead. A screenshot helps.

Security problems go to a [private advisory](https://github.com/martinnicev/CoinBlockLauncher/security/advisories/new), not a public issue.

## Ground rules

- **Bring Your Own Files.** Never add, link to or describe where to get ROMs, disc images, BIOS, firmware, keys or game artwork. Box art is fetched at runtime only and never committed.
- Downloads only come from the hosts in `ALLOWED_HOSTS` (`coinblock/catalog.py`). A new native port is pinned to one release file and its SHA-256 (`PORT_PINS`), and starts as `vetted: false`.
- Keep the app's look and its plain, friendly wording. Simple mode hides paths and arguments.

## Running it from source

```
python -m pip install -r requirements.txt
python main.py --debug                          :: the real app (Windows, WebView2)
python -m http.server 8000                      :: then http://localhost:8000/ui/index.html?mock=1
```

The browser preview uses `tools/mock_api.js` instead of Python. Add `&update=1` to pretend a new version is out and `&crashed=1` to show the crash bar.

## Tests (all three must pass before a push)

```
python -m unittest discover -s tests            :: core, updater, installer logic (no game data, no network)
python tools/ui_e2e.py                          :: headless Chromium against the mock backend (pip install playwright)
python tools/controller_e2e/wizard_e2e.py       :: controller wizard against a virtual SDL pad
```

A change to the UI usually needs the same change in `tools/mock_api.js` and a check in `tools/ui_e2e.py`.

## Building

- `build_exe.bat` builds `CoinBlockLauncher.exe` (Python 3.10 to 3.13, 64-bit).
- The installer is `packaging/CoinBlockLauncher.iss` (Inno Setup 6): `iscc /DAppVersion=2026.12.03 packaging\CoinBlockLauncher.iss` after building the exe.
- GitHub Actions (`.github/workflows/build.yml`) runs the tests, builds the exe, the zip and the installer, installs and uninstalls it as a smoke test, and writes `SHA256SUMS.txt` and signed build provenance.

## Releases

- Versions are dates in Europe/Sofia time: `2026.12.03`, and a second release that day is `2026.12.03.1`. Set `__version__` in `coinblock/__init__.py`, `packaging/version_info.txt` and `packaging/README.txt`, and add a section to `CHANGELOG.md`.
- Push to a branch, wait for CI, fast-forward `main`, then tag `vYYYY.MM.DD`. The tag's CI run attaches `CoinBlockLauncher.zip`, `CoinBlockLauncher-Setup.exe` and `SHA256SUMS.txt` to the release. The app's updater needs all three.

## Pull requests

Small and focused is best. Say what you tested and on which Windows version. By contributing you agree your work is released under the MIT license.
