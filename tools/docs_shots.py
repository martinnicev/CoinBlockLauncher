"""Retakes the project page pictures (docs/img/*.png and the README's tour.gif) from the real UI.

    pip install playwright pillow && python -m playwright install chromium
    python tools/docs_shots.py

Runs ui/ against the mock backend (tools/mock_api.js), like tools/ui_e2e.py. Dev only.
"""
from __future__ import annotations

import io
import sys
import urllib.request
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ui_e2e import serve, version_script  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "docs" / "img"


def main() -> int:
    srv, port = serve()
    frames: list[bytes] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 820})

        def via_python(route):
            try:
                with urllib.request.urlopen(route.request.url, timeout=20) as r:
                    route.fulfill(status=r.status, body=r.read(), headers={"content-type": "image/png"})
            except Exception:
                route.fulfill(status=404, body=b"")
        page.route("https://raw.githubusercontent.com/**", via_python)
        page.add_init_script(version_script())  # the real version in the header, not a placeholder
        page.goto(f"http://127.0.0.1:{port}/ui/index.html?mock=1")
        page.wait_for_selector("#wizard:not(.hidden)")
        page.wait_for_timeout(5000)  # let the update toasts fade

        def snap(name: str | None) -> None:
            page.mouse.move(2, 2)
            page.wait_for_timeout(500)
            png = page.screenshot()
            frames.append(png)
            if name:
                (IMG / f"{name}.png").write_bytes(png)

        snap("start")
        page.click("#qsFind")
        page.wait_for_selector("#qsGames .qs-game")
        snap("found")
        page.click("#qsGo")
        page.wait_for_function("document.querySelector('#qsWorkTitle').textContent.includes(\"You're ready\")", timeout=20000)
        snap("ready")
        page.click("#qsPlay")
        page.wait_for_selector("#wizard.hidden", state="attached")
        page.wait_for_timeout(6000)  # covers, toasts
        snap("library")
        page.click('.card[data-id="smw"] .meta h3')
        page.wait_for_timeout(1200)
        snap("game")
        page.keyboard.press("Escape")
        page.locator("body").press("t")
        page.wait_for_timeout(2500)
        snap(None)
        browser.close()
    srv.shutdown()
    imgs = [Image.open(io.BytesIO(b)).convert("RGB").resize((880, 563), Image.LANCZOS) for b in frames]
    pal = [im.quantize(colors=255, method=Image.Quantize.MEDIANCUT) for im in imgs]
    pal[0].save(IMG / "tour.gif", save_all=True, append_images=pal[1:], duration=2200, loop=0, optimize=True)
    print("docs pictures written:", ", ".join(p.name for p in sorted(IMG.iterdir())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
