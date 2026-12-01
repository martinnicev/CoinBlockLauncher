"""Headless UI check of the dashboard against the mock backend (tools/mock_api.js).

    pip install playwright && python -m playwright install chromium
    python tools/ui_e2e.py            (add --shots DIR to save screenshots)

Runs the real ui/ files in Chromium (the engine behind WebView2) and drives them the
way a player would: filters, covers, the game page's region note, Find my games and
the quick-start choice between PC versions and emulators. Fails on any JS error.
Dev only; nothing here ships in MarioHub.exe.
"""
from __future__ import annotations

import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent


def serve() -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a, **k: None  # type: ignore[attr-defined]
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def main() -> int:
    shots = None
    if "--shots" in sys.argv:
        shots = Path(sys.argv[sys.argv.index("--shots") + 1])
        shots.mkdir(parents=True, exist_ok=True)
    srv, port = serve()
    errors: list[str] = []
    checks = 0

    def check(cond: bool, what: str) -> None:
        nonlocal checks
        checks += 1
        if not cond:
            errors.append(what)
            print("FAIL", what)
        else:
            print("ok  ", what)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1366, "height": 820})
        page.on("pageerror", lambda e: errors.append(f"JS error: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" and "Failed to load resource" not in m.text else None)
        if "--direct" not in sys.argv:
            # fetch the cover images through Python, so the check also works behind a proxy that
            # Chromium can't use (CI sandboxes); the bytes are the real libretro thumbnails
            import urllib.request

            def via_python(route):
                try:
                    with urllib.request.urlopen(route.request.url, timeout=20) as r:
                        route.fulfill(status=r.status, body=r.read(), headers={"content-type": "image/png"})
                except Exception:
                    route.fulfill(status=404, body=b"")
            page.route("https://raw.githubusercontent.com/**", via_python)
        # remember every toast, since they fade out on their own
        page.add_init_script("""window.__toasts = [];
            new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => n.textContent && window.__toasts.push(n.textContent))))
              .observe(document, { childList: true, subtree: true });""")
        page.goto(f"http://127.0.0.1:{port}/ui/index.html?mock=1")
        page.wait_for_selector(".card")
        cards = lambda: page.locator("#grid .card").count()  # noqa: E731

        # first run: quick start opens; the update toast names the new games
        page.wait_for_selector("#wizard:not(.hidden)")
        check(True, "quick start opens on first run")
        try:
            page.wait_for_function("window.__toasts.some((t) => t.includes('7 Paper Mario games'))", timeout=15000)
            check(True, "update toast mentions the Paper Mario games")
        except Exception:
            check(False, "update toast mentions the Paper Mario games")
        if shots:
            page.screenshot(path=str(shots / "1-wizard.png"))

        # Find my games -> region check + PC/emulator choice
        page.click("#qsFind")
        page.wait_for_selector("#qsGames .qs-game")
        check(page.locator("#qsGames .pill.region-bad").count() == 2, "wrong-region dumps are flagged in the found list")
        check(not page.locator("#qsRegion").is_hidden(), "region note explains the emulator fallback")
        check("sm64coopdx" in page.locator("#qsRegion").inner_text(), "region note names the PC version")
        if shots:
            page.screenshot(path=str(shots / "2-found.png"))
        page.click('.qs-opt[data-how="emulator"]')
        check(page.locator('.qs-opt.active').get_attribute("data-how") == "emulator", "emulators-only option selects")
        check(page.locator("#qsRegion").is_hidden(), "region note hides for emulators-only")
        check(page.evaluate("window.MarioHubMockApi.get_settings().then(r => r.settings.prefer_native)") is False,
              "emulators-only turns PC versions off")
        page.click("#qsGo")
        page.wait_for_function("document.querySelector('#qsWorkTitle').textContent.includes(\"You're ready\")", timeout=15000)
        check("PC version" not in page.locator("#qsSteps").inner_text(), "emulators-only installs no PC versions")
        page.click("#qsPlay")
        page.wait_for_selector("#wizard.hidden", state="attached")

        # library
        total = cards()
        check(total == 33, f"33 games in the library (got {total})")

        # covers
        page.wait_for_function("document.querySelectorAll('#grid .card .art img[src^=\"https://raw.githubusercontent.com/libretro-thumbnails/\"]').length >= 26", timeout=15000)
        n_art = page.locator('#grid .card .art img[src^="https://raw.githubusercontent.com/"]').count()
        check(n_art == 26, f"box art for every game with a source (got {n_art}, Switch keeps drawn covers)")
        page.wait_for_timeout(1500)
        loaded = page.evaluate("Array.from(document.querySelectorAll('#grid .card .art img')).filter(i => i.src.startsWith('https://raw') && i.naturalWidth > 0).length")
        check(loaded >= 20, f"covers actually load from libretro-thumbnails ({loaded})")

        # filters
        page.click('#fSeries button[data-v="paper_mario"]')
        check(cards() == 7, "Paper Mario filter shows 7 games")
        page.click('#fInstalled button[data-v="installed"]')
        n = cards()
        check(n == 3, f"Installed + Paper Mario shows the 3 linked ones (got {n})")
        page.select_option("#fConsole", "GameCube")
        check(cards() == 1, "console filter narrows to GameCube")
        check(not page.locator("#fClear").is_hidden(), "Clear filters appears")
        page.select_option("#fConsole", "Wii U")
        check(cards() == 0 and "Clear filters" in page.locator("#emptyState").inner_text(), "empty state offers to clear")
        if shots:
            page.screenshot(path=str(shots / "3-empty-filters.png"))
        page.click("#emptyClear")
        check(cards() == 33, "clearing filters brings everything back")
        page.click('#fInstalled button[data-v="missing"]')
        check(cards() == 33 - page.evaluate("window.MarioHubMockApi.get_library().then(l => l.games.filter(g => g.linked).length)"),
              "Not installed shows the unlinked games")
        page.click('#fInstalled button[data-v="all"]')
        page.reload()
        page.wait_for_selector("#wizard:not(.hidden)")  # the mock backend starts fresh: first run again
        page.click("#wzSkip")
        check(page.locator('#fInstalled button.active').get_attribute("data-v") == "all", "filters are remembered across restarts")
        # keyboard: I cycles installed, Esc clears
        page.locator("body").press("i")
        check(page.locator('#fInstalled button.active').get_attribute("data-v") == "installed", "I key cycles the installed filter")
        page.locator("body").press("Escape")
        check(page.locator('#fInstalled button.active').get_attribute("data-v") == "all", "Esc clears filters")

        # game page: region warning for the Japanese SM64
        page.click('#fSeries button[data-v="mario"]')
        check(page.locator('.card[data-id="sm64"] .region-flag').count() == 1, "card shows a region flag")
        page.click('.card[data-id="sm64"]')
        page.wait_for_selector("#drawer[aria-hidden=false], #drawer.open", timeout=5000)
        note = page.locator("#dRegion .region-note.bad")
        check(note.count() == 1 and "USA" in note.inner_text(), "game page explains the USA-only PC version")
        if shots:
            page.screenshot(path=str(shots / "4-region.png"))
        page.keyboard.press("Escape")
        page.click('#fSeries button[data-v="all"]')
        page.click('.card[data-id="ttyd"]')
        page.wait_for_timeout(300)
        check("matches" in page.locator("#dRegion").inner_text(), "matching region is confirmed")
        page.keyboard.press("Escape")

        # themes and game pages
        check(page.evaluate("document.documentElement.dataset.theme") == "dark", "underground (dark) theme by default")
        page.click("#themeBtn")
        check(page.evaluate("document.documentElement.dataset.theme") == "light", "theme button switches to overworld")
        check(page.evaluate("window.MarioHubMockApi.get_settings().then(r => r.settings.theme)") == "light", "theme is saved in settings")
        page.click('.card[data-id="ttyd"] .meta h3')
        page.wait_for_timeout(300)
        check(page.locator("#drawer").get_attribute("data-motif") == "paper", "Paper Mario page uses the paper look")
        check(page.locator("#dTagline").inner_text() != "", "game page has its own line")
        page.keyboard.press("Escape")
        page.click('.card[data-id="sml"] .meta h3')
        page.wait_for_timeout(300)
        check(page.locator("#drawer").get_attribute("data-motif") == "gameboy", "Game Boy page goes green")
        page.keyboard.press("Escape")
        page.locator("body").press("t")
        check(page.evaluate("document.documentElement.dataset.theme") == "dark", "T key switches back")

        # settings: covers toggle
        page.click("#settingsBtn")
        check(page.locator("#sCovers").is_checked(), "Download covers is on by default")
        check(page.locator("#sNative").locator("xpath=ancestor::div[contains(@class,'s-row')]").is_visible(),
              "Prefer PC versions is visible in simple mode")
        if shots:
            page.screenshot(path=str(shots / "5-settings.png"))
        page.keyboard.press("Escape")
        if shots:
            page.screenshot(path=str(shots / "6-library.png"))

        # Emulators & Ports (warp zone): two paths, tabs, a score, "Use mine…" on every row
        page.click("#setupBtn")
        page.wait_for_selector("#setup:not(.hidden) #suList .rn")
        check(page.locator("#suGetAll").is_visible() and page.locator("#suHave").is_visible(), "setup shows both paths: get them / have my own")
        rows = page.locator("#suList > .rn").count()
        mine = page.locator('#suList > .rn [data-act="pick-native-su"]').count()
        check(rows > 0 and rows == mine, f"every PC port row has Use mine… ({mine}/{rows})")
        check("set up" in page.locator("#suScore").inner_text(), "setup score shows how many are set up")
        page.click('#suTabs [data-sutab="emus"]')
        check(page.locator('#suList [data-act="pick-runner"]').count() > 0 and page.locator('#suList [data-act="pick-native-su"]').count() == 0,
              "Emulators tab lists the emulators only")
        if shots:
            page.screenshot(path=str(shots / "7-setup.png"))
        b = page.locator('#suList [data-act="install-runner"]').first
        if b.count():
            b.click()
            page.wait_for_timeout(500)
            n1 = page.evaluate("document.querySelector('#suList .inst:not(.hidden)') && document.querySelector('#suList .inst:not(.hidden)').dataset.ikey")
            page.evaluate("window.__inst = document.querySelector('#suList .inst:not(.hidden)')")
            page.wait_for_timeout(400)
            check(bool(n1) and page.evaluate("window.__inst && window.__inst.isConnected"), "install progress bar updates in place (no flicker)")
        page.click("#suClose")

        # the yellow outline follows the mouse
        page.locator("#grid .card").nth(2).hover()
        check("focused" in (page.locator("#grid .card").nth(2).get_attribute("class") or ""), "hovering a card moves the yellow outline to it")
        browser.close()
    srv.shutdown()
    print(f"\n{checks} checks, {len(errors)} problems")
    for e in errors:
        print("  -", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
