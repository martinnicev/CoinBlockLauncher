"""Draws CoinBlock Launcher's icon: an original coin block with a pixel "?".

    python tools/make_icon.py

Writes assets/icon.png (1024 px), ui/icon.png (128 px), docs/img/icon.png (256 px) and
assets/coinblock.ico (16-256 px). Everything is drawn here from rectangles; no sprite
or image from any game is used. The same 7x10 "?" grid is used by ui/styles.css.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent

Q = [".XXXXX.",
     "XX...XX",
     "XX...XX",
     ".....XX",
     "....XX.",
     "...XX..",
     "...XX..",
     ".......",
     "...XX..",
     "...XX.."]

GOLD, GOLD_LIGHT, GOLD_DARK = (248, 184, 0), (255, 216, 74), (216, 136, 0)
OUTLINE, RIVET, CREAM = (92, 42, 0), (139, 69, 19), (255, 246, 216)


def draw(size: int = 1024) -> Image.Image:
    s = size / 1024
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    box = [int(64 * s), int(64 * s), int(960 * s), int(960 * s)]
    r = int(120 * s)
    d.rounded_rectangle(box, r, fill=OUTLINE)                                   # outline
    inner = [box[0] + int(44 * s), box[1] + int(44 * s), box[2] - int(44 * s), box[3] - int(44 * s)]
    d.rounded_rectangle(inner, int(80 * s), fill=GOLD_DARK)                     # shade (bottom/right)
    d.rounded_rectangle([inner[0], inner[1], inner[2] - int(40 * s), inner[3] - int(40 * s)],
                        int(80 * s), fill=GOLD_LIGHT)                           # light (top/left)
    d.rounded_rectangle([inner[0] + int(34 * s), inner[1] + int(34 * s), inner[2] - int(40 * s), inner[3] - int(40 * s)],
                        int(56 * s), fill=GOLD)                                 # face
    rv = int(34 * s)
    for cx, cy in ((inner[0] + 90 * s, inner[1] + 90 * s), (inner[2] - 120 * s, inner[1] + 90 * s),
                   (inner[0] + 90 * s, inner[3] - 120 * s), (inner[2] - 120 * s, inner[3] - 120 * s)):
        d.rectangle([cx - rv, cy - rv, cx + rv, cy + rv], fill=RIVET)
    px = 52 * s                                                                 # one "?" pixel
    ox = 512 * s - 3.5 * px - 14 * s
    oy = 512 * s - 5 * px - 14 * s
    for shadow, colour in ((int(28 * s), OUTLINE), (0, CREAM)):
        for y, row in enumerate(Q):
            for x, c in enumerate(row):
                if c == "X":
                    d.rectangle([ox + x * px + shadow, oy + y * px + shadow,
                                 ox + (x + 1) * px + shadow - 1, oy + (y + 1) * px + shadow - 1], fill=colour)
    return im


def main() -> None:
    big = draw(1024)
    big.save(ROOT / "assets" / "icon.png")
    big.resize((128, 128), Image.LANCZOS).save(ROOT / "ui" / "icon.png")
    (ROOT / "docs" / "img").mkdir(parents=True, exist_ok=True)
    big.resize((256, 256), Image.LANCZOS).save(ROOT / "docs" / "img" / "icon.png")
    big.save(ROOT / "assets" / "coinblock.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icons written")


if __name__ == "__main__":
    main()
