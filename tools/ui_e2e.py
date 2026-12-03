"""Headless UI check of the dashboard against the mock backend (tools/mock_api.js).

    pip install playwright && python -m playwright install chromium
    python tools/ui_e2e.py            (add --shots DIR to save screenshots)

Runs the real ui/ files in Chromium (the engine behind WebView2) and drives them the
way a player would: filters, covers, the game page's region note, Find my games and
the quick-start choice between PC versions and emulators. Fails on any JS error.
Dev only; nothing here ships in CoinBlockLauncher.exe.
"""
from __future__ import annotations

import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent


def app_version() -> str:
    """__version__ from coinblock/__init__.py (the mock backend shows it in the header)."""
    import re
    m = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "coinblock" / "__init__.py").read_text(encoding="utf-8"))
    return m.group(1) if m else "0.0.0-dev"


def version_script() -> str:
    import json
    return f"window.COINBLOCK_MOCK_VERSION = {json.dumps(app_version())};"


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
        page.add_init_script(version_script())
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
        check(page.evaluate("window.CoinBlockMockApi.get_settings().then(r => r.settings.prefer_native)") is False,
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
        check(cards() == 33 - page.evaluate("window.CoinBlockMockApi.get_library().then(l => l.games.filter(g => g.linked).length)"),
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
        check(page.evaluate("window.CoinBlockMockApi.get_settings().then(r => r.settings.theme)") == "light", "theme is saved in settings")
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

        # ? blocks: each locked game gets its era's block; old eras step at their own frame rate
        page.evaluate("document.querySelector('#grid').scrollTop = 0")
        want = {"smb1": "nes", "smas": "nes", "smw": "snes", "sml2": "gb", "sms": "n64gc", "paper_mario": "paper",
                "nsmb_wii": "glossy", "sm3dl": "glossy", "smo": "switch", "origami_king": "paper"}
        eras = page.evaluate("""Object.fromEntries(Array.from(document.querySelectorAll('#grid .card'))
            .map(c => [c.dataset.id, (c.querySelector('.qblock') || {dataset: {}}).dataset.era || null]))""")
        locked = {k: v for k, v in want.items() if eras.get(k)}
        check(len(locked) >= 6 and all(eras[k] == v for k, v in locked.items()),
              f"? blocks use their game's era ({len(locked)} checked: {', '.join(f'{k}={eras[k]}' for k in locked)})")
        check({"nes", "snes", "gb", "n64gc", "glossy", "switch", "paper"} <= set(v for v in eras.values() if v),
              "all seven ? block styles appear in the library")
        fps = page.evaluate("""(() => {
            const kf = {};
            for (const sh of document.styleSheets) for (const r of sh.cssRules) if (r.type === 7) kf[r.name] = r.cssRules.length - 1;
            const one = (era, part) => { const el = document.querySelector(`.qblock[data-era="${era}"]`);
              let cs = getComputedStyle(part ? el.querySelector(part) : el);
              if (!part && cs.animationName === 'none') cs = getComputedStyle(el, '::after');  // glint only
              const name = cs.animationName.split(',')[0].trim(), dur = parseFloat(cs.animationDuration);
              return { name, tf: cs.animationTimingFunction, fps: kf[name] ? Math.round(kf[name] / dur) : null }; };
            return { nes: one('nes', '.qg'), gb: one('gb', '.qg'), snes: one('snes', '.qg'),
                     n64gc: one('n64gc'), glossy: one('glossy'), sw: one('switch'), paper: one('paper') };
        })()""")
        check(fps["nes"]["fps"] == 8 and "steps" in fps["nes"]["tf"], f"NES ? flashes at 8 fps in steps ({fps['nes']})")
        check(fps["gb"]["fps"] == 8 and "steps" in fps["gb"]["tf"], f"Game Boy ? flashes at 8 fps in steps ({fps['gb']})")
        check(fps["snes"]["fps"] == 12 and "steps" in fps["snes"]["tf"], f"SNES ? turns at 12 fps in steps ({fps['snes']})")
        check(all(fps[k]["name"] != "none" and "steps" not in fps[k]["tf"] for k in ("n64gc", "glossy", "sw", "paper")),
              f"N64 and later ? blocks animate smoothly ({ {k: fps[k]['name'] + ' ' + fps[k]['tf'] for k in ('n64gc', 'glossy', 'sw', 'paper')} })")
        c1 = page.evaluate("getComputedStyle(document.querySelector('.qblock[data-era=nes] .qg')).backgroundColor")
        page.wait_for_timeout(1000)
        c2 = page.evaluate("getComputedStyle(document.querySelector('.qblock[data-era=nes] .qg')).backgroundColor")
        check(c1 != c2, f"NES ? actually changes shade over time ({c1} -> {c2})")

        # readable text in both themes (WCAG 4.5:1 for body text)
        contrast_js = """(() => {
            const rgb = (s) => { const m = s.match(/[\\d.]+/g).map(Number); return { r: m[0], g: m[1], b: m[2], a: m.length > 3 ? m[3] : 1 }; };
            const over = (f, b) => ({ r: f.r * f.a + b.r * (1 - f.a), g: f.g * f.a + b.g * (1 - f.a), b: f.b * f.a + b.b * (1 - f.a), a: 1 });
            const lum = (c) => [c.r, c.g, c.b].map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); })
                                .reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
            const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
            const root = getComputedStyle(document.documentElement);
            const page = rgb(document.documentElement.dataset.theme === 'light' ? 'rgb(255,243,223)' : 'rgb(23,13,4)');  // the page tint over the bricks
            const card = over(rgb(getComputedStyle(document.querySelector('#grid .card')).backgroundColor), page);
            const col = (sel) => rgb(getComputedStyle(document.querySelector(sel)).color);
            const gold = rgb('rgb(248,184,0)');
            const out = {
              title_on_card: ratio(col('#grid .card .meta h3'), card),
              meta_on_card: ratio(col('#grid .card .meta p'), card),
              text_on_page: ratio(rgb(root.getPropertyValue('--text').trim().replace(/^#(..)(..)(..)$/, (m, a, b, c) => `rgb(${parseInt(a,16)},${parseInt(b,16)},${parseInt(c,16)})`)), page),
              muted_on_page: ratio(rgb(root.getPropertyValue('--muted').trim().replace(/^#(..)(..)(..)$/, (m, a, b, c) => `rgb(${parseInt(a,16)},${parseInt(b,16)},${parseInt(c,16)})`)), page),
              primary_button: ratio(col('#grid .card .btn.primary'), gold),
            };
            for (const k in out) out[k] = Math.round(out[k] * 100) / 100;
            return out; })()"""
        for theme in ("dark", "light"):
            if page.evaluate("document.documentElement.dataset.theme") != theme:
                page.locator("body").press("t")
                page.wait_for_timeout(400)
            ratios = page.evaluate(contrast_js)
            check(min(ratios.values()) >= 4.5, f"{theme}: text contrast at least 4.5:1 {ratios}")
            check(page.evaluate("document.querySelector('.logo-text').scrollWidth <= document.querySelector('.brand').clientWidth + 4"),
                  f"{theme}: the CoinBlock Launcher logo fits")
            if shots:
                page.evaluate("document.querySelector('#grid').scrollTop = 0")
                page.mouse.move(5, 5)
                page.wait_for_timeout(300)
                page.screenshot(path=str(shots / f"8-library-{theme}.png"))
        if page.evaluate("document.documentElement.dataset.theme") != "dark":
            page.locator("body").press("t")

        # a close-up of the seven ? block styles, and the same page with reduced motion
        if shots:
            zoom = browser.new_page(viewport={"width": 760, "height": 150}, device_scale_factor=2)
            zoom.goto(f"http://127.0.0.1:{port}/ui/index.html")
            for theme in ("dark", "light"):
                zoom.evaluate("""(t) => { document.documentElement.dataset.theme = t; document.body.innerHTML =
                  '<div style="display:flex;gap:34px;padding:26px 30px;align-items:flex-start">' +
                  ['nes','snes','gb','n64gc','glossy','switch','paper'].map(e => '<div style="text-align:center;font:600 11px sans-serif;color:var(--muted)">' +
                    '<div class="lock" style="position:static;display:block;height:66px"><div class="padlock qblock" data-era="' + e + '"><i class="qg"></i></div></div>' + e + '</div>').join('') + '</div>'; }""", theme)
                zoom.wait_for_timeout(700)
                zoom.screenshot(path=str(shots / f"9-qblocks-{theme}.png"))
            zoom.close()
        calm = browser.new_page(viewport={"width": 1366, "height": 820}, reduced_motion="reduce")
        calm.goto(f"http://127.0.0.1:{port}/ui/index.html?mock=1")
        calm.wait_for_selector("#grid .card .qblock")
        moving = calm.evaluate("""Array.from(document.querySelectorAll('.qblock, .qblock .qg')).filter(e =>
            getComputedStyle(e).animationName !== 'none' || getComputedStyle(e, '::before').animationName !== 'none').length""")
        check(moving == 0, f"reduced motion: ? blocks hold still ({moving} animating)")
        calm.close()

        # ---- updates, crash note, diagnostics, unreviewed ports (Part B) ----
        up = browser.new_page(viewport={"width": 1366, "height": 820})
        up.on("pageerror", lambda e: errors.append(f"JS error (update page): {e}"))
        up.add_init_script(version_script())
        up.add_init_script("window.__toasts = []; new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => n.textContent && window.__toasts.push(n.textContent)))).observe(document, { childList: true, subtree: true });")
        up.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=f"http://127.0.0.1:{port}")
        up.goto(f"http://127.0.0.1:{port}/ui/index.html?mock=1&update=1&crashed=1")
        up.wait_for_selector("#wizard:not(.hidden)")
        up.click("#wzSkip")
        up.wait_for_selector("#updateBar:not(.hidden)", timeout=8000)
        check("2099.01.01" in up.locator("#ubText").inner_text() + up.locator("#ubSub").inner_text(),
              "update banner names the new version (?update=1)")
        check(up.locator("#ubUpdate").inner_text().strip() == "Update now", "update banner offers Update now")
        check(not up.locator("#crashBar").is_hidden(), "crash bar shows after an unclean exit (?crashed=1)")
        if shots:
            up.mouse.move(5, 5)
            up.wait_for_timeout(300)
            up.screenshot(path=str(shots / "10-update-and-crash-bars.png"))
        up.click("#ubNotes")
        up.wait_for_selector("#notes:not(.hidden)")
        check("Mock update" in up.locator("#ntBody").inner_text() and up.locator("#ntBody b, #ntBody strong").count() > 0,
              "What's new renders the release notes")
        if shots:
            up.screenshot(path=str(shots / "11-whats-new.png"))
        up.click("#ntClose")
        up.click("#ubUpdate")
        try:
            up.wait_for_function("document.querySelector('#ubUpdate').textContent.includes('Restart')", timeout=8000)
            check(True, "download finishes and the banner offers Restart now")
        except Exception:
            check(False, "download finishes and the banner offers Restart now")
        if shots:
            up.screenshot(path=str(shots / "12-update-ready.png"))
        # crash bar: Copy diagnostics puts the text on the clipboard and dismisses the bar
        up.click("#cbCopy")
        up.wait_for_selector("#crashBar.hidden", state="attached", timeout=5000)
        check(up.evaluate("window.__toasts.some((t) => t.includes('Diagnostics copied'))"), "Copy diagnostics confirms with a toast")
        check(up.evaluate("window.CoinBlockMockApi.get_app_info().then(r => r.crashed)") is False, "crash note is dismissed after copying")
        diag = up.evaluate("navigator.clipboard.readText().catch(() => '')") or up.evaluate("window.CoinBlockMockApi._diag()")
        check("CoinBlock Launcher" in diag and "log lines" in diag, "diagnostics text has the version and log tail")
        # Settings > Copy diagnostics too
        up.click("#settingsBtn")
        check(up.locator("#sDiag").is_visible() and up.locator("#sUpdates").is_checked(), "Settings has Copy diagnostics and the update switch")
        n_toasts = up.evaluate("window.__toasts.length")
        up.click("#sDiag")
        up.wait_for_function(f"window.__toasts.length > {n_toasts}", timeout=5000)
        check(up.evaluate("window.__toasts.slice(-3).some((t) => t.includes('Diagnostics copied'))"), "Settings > Copy diagnostics copies")
        if shots:
            up.screenshot(path=str(shots / "13-settings-partb.png"))
        up.keyboard.press("Escape")
        # unreviewed port: badge on the card, then the one-time confirm dialog before install
        up.click("#setupBtn")
        up.wait_for_selector('#setup:not(.hidden) #suList .rn[data-game="smb3"]')
        row = up.locator('#suList .rn[data-game="smb3"]')
        check(row.locator(".pill.unreviewed").count() == 1, "unreviewed port shows the Community build, not reviewed badge")
        check(up.locator('#suList .rn[data-game="paper_mario"] .pill.reviewed').count() == 1, "reviewed port shows Reviewed")
        row.locator('[data-act="install-port"]').click()
        up.wait_for_selector("#portWarn:not(.hidden)", timeout=5000)
        check(up.locator("#pwInstall").is_disabled(), "confirm dialog: Install stays off until I understand is ticked")
        if shots:
            up.wait_for_timeout(400)
            up.screenshot(path=str(shots / "14-port-warning.png"))
        up.click("#pwnCancel")
        up.wait_for_selector("#portWarn.hidden", state="attached")
        check(up.evaluate("window.CoinBlockMockApi.port_gate('smb3', 0).then(g => g.needs_ack)") is True, "Cancel installs nothing and remembers nothing")
        row.locator('[data-act="install-port"]').click()
        up.wait_for_selector("#portWarn:not(.hidden)")
        up.check("#pwAgree")
        check(not up.locator("#pwInstall").is_disabled(), "ticking I understand enables Install")
        up.click("#pwInstall")
        up.wait_for_selector("#portWarn.hidden", state="attached")
        up.wait_for_timeout(800)
        check(up.evaluate("window.CoinBlockMockApi.port_gate('smb3', 0).then(g => g.acknowledged && !g.needs_ack)") is True,
              "confirmed port is remembered (asked once per port)")
        up.close()
        browser.close()
    srv.shutdown()
    print(f"\n{checks} checks, {len(errors)} problems")
    for e in errors:
        print("  -", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
