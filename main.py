"""CoinBlock Launcher entry point.

Run from source:   python main.py
Build the exe:     double-click build_exe.bat (Windows)

Flags:
  --debug        open WebView2 dev tools
  --check        validate the manifest and folder layout, print a report, exit
  --apply-update PLAN   (internal) the update helper: wait for the app to close, replace its
                        files, start it again. See coinblock/updater.py
  --after-update RESULT (internal) the helper's report, shown once after an update
"""
from __future__ import annotations

import sys

from coinblock import APP_NAME, __version__, paths
from coinblock.manifest import ManifestError, load


def run_check() -> int:
    created = paths.ensure_layout().get("manifest_created")
    print(f"{APP_NAME} {__version__}")
    print(f"Frozen      : {paths.is_frozen()}")
    print(f"Mode        : {paths.install_mode()}")
    print(f"Data folder : {paths.base_dir()}")
    print(f"UI folder   : {paths.ui_dir()}")
    print(f"Default manifest (bundled): {paths.bundled_manifest_path()}")
    if created:
        print("First run   : copied the default manifest next to the exe")
    try:
        m = load()
    except ManifestError as exc:
        print(f"Manifest    : ERROR\n{exc}")
        return 1
    print(f"Manifest    : OK, {len(m.games)} games")
    return 0


def _arg(flag: str) -> str | None:
    if flag in sys.argv:
        i = sys.argv.index(flag)
        return sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
    return None


def main() -> int:
    plan = _arg("--apply-update")
    if plan is not None:
        from pathlib import Path

        from coinblock import updater
        return updater.apply_from_plan(Path(plan))
    if "--check" in sys.argv:
        return run_check()

    import logging
    import threading

    import webview  # imported here so --check works without a GUI stack
    from coinblock import applog, updater
    from coinblock.api import Api

    try:
        paths.ensure_layout()
        applog.setup()
        session = applog.start_session()
        after = _arg("--after-update")
        after_update = updater.read_result(after) if after else None
        if after_update:
            logging.getLogger("coinblock").info("update result: %s", {k: v for k, v in after_update.items() if k != "log"})
        threading.Thread(target=updater.cleanup_old_work, daemon=True).start()
        api = Api(session=session, after_update=after_update)
    except OSError as exc:
        # e.g. CoinBlockLauncher.exe was put in Program Files or another read-only folder:
        # it can't create its data folders next to itself. Say so instead of
        # silently exiting (the exe has no console).
        import html
        msg = (f"<body style='font-family:Segoe UI,sans-serif;background:#0b0f1e;color:#f3f5ff;padding:32px'>"
               f"<h2>CoinBlock Launcher can't create its folders</h2>"
               f"<p>CoinBlock Launcher keeps its settings, emulators list and linked games in folders next to "
               f"CoinBlockLauncher.exe, but it can't write to:</p><pre>{html.escape(str(paths.base_dir()))}</pre>"
               f"<p>Move CoinBlockLauncher.exe into a folder of its own that you can write to, for example "
               f"<code>D:\\Games\\CoinBlockLauncher\\</code> or <code>Documents\\CoinBlockLauncher\\</code> "
               f"(not Program Files), and open it again.</p><p style='color:#9aa3c7'>{html.escape(str(exc))}</p></body>")
        webview.create_window(APP_NAME, html=msg, width=720, height=420)
        webview.start(gui="edgechromium" if sys.platform == "win32" else None)
        return 1
    index = paths.ui_dir() / "index.html"
    window = webview.create_window(
        f"{APP_NAME}",
        url=str(index),
        js_api=api,
        width=1366,
        height=820,
        min_size=(1024, 640),
        background_color="#0b0f1e",
        text_select=False,
    )
    api._attach_window(window)

    def bind_drop() -> None:
        # pywebview >= 5 exposes the real filesystem path of dropped files
        # (pywebviewFullPath) to Python DOM handlers.
        try:
            from webview.dom import DOMEventHandler

            window.dom.document.events.drop += DOMEventHandler(api._handle_native_drop, True, True)
            window.dom.document.events.dragover += DOMEventHandler(lambda e: None, True, True)
        except Exception as exc:  # older pywebview: picker still works
            print(f"[CoinBlock Launcher] drag & drop unavailable: {exc}")

    window.events.loaded += bind_drop
    gui = "edgechromium" if sys.platform == "win32" else None
    try:
        webview.start(debug="--debug" in sys.argv, gui=gui)
    finally:
        api.finish_update_on_exit()  # a downloaded update is applied once the window is gone
        applog.end_session()
    return 0


if __name__ == "__main__":
    sys.exit(main())
