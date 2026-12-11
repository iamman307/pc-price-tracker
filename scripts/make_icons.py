"""Draw the PWA icons into site/icons/ (original artwork, no brand logos).

    pip install -r requirements-dev.txt
    python scripts/make_icons.py            # writes site/icons/*.png

A falling price line with an arrowhead, white on the site's accent colour
(``--accent`` in site/style.css). Drawn at 4x and downsampled for smooth edges.

- icon-192.png / icon-512.png: rounded square on a transparent background
- icon-512-maskable.png: full-bleed square; the drawing stays inside the
  central 80% circle (the maskable "safe zone"), checked below
- apple-touch-icon.png: 180x180, opaque full-bleed square (iOS rounds it)
"""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "icons"
SCALE = 4

# the line, in a 0..1 "content box" (y grows downwards: the price falls)
LINE = [(0.00, 0.12), (0.32, 0.46), (0.52, 0.30), (0.86, 0.74)]
HEAD = 0.26      # arrowhead length, content-box units
WIDTH = 0.11     # stroke width, content-box units


def accent() -> str:
    css = (ROOT / "site" / "style.css").read_text(encoding="utf-8")
    m = re.search(r"--accent:\s*(#[0-9a-fA-F]{6})", css)
    if not m:
        sys.exit("site/style.css: --accent not found")
    return m.group(1)


def _arrow(p_from, p_to):
    """Triangle for an arrowhead whose tip is past p_to along the last segment."""
    dx, dy = p_to[0] - p_from[0], p_to[1] - p_from[1]
    n = math.hypot(dx, dy)
    ux, uy = dx / n, dy / n
    tip = (p_to[0] + ux * HEAD * 0.55, p_to[1] + uy * HEAD * 0.55)
    base = (tip[0] - ux * HEAD, tip[1] - uy * HEAD)
    px, py = -uy * HEAD * 0.55, ux * HEAD * 0.55
    return [tip, (base[0] + px, base[1] + py), (base[0] - px, base[1] - py)]


def shapes(box: tuple[float, float, float]):
    """Line points and arrow triangle in icon units (0..1). box = (x0, y0, side)."""
    x0, y0, side = box
    tri = _arrow(LINE[-2], LINE[-1])
    # the stroke ends at the arrow's base so the tip stays sharp
    pts = LINE[:-1] + [((tri[1][0] + tri[2][0]) / 2, (tri[1][1] + tri[2][1]) / 2)]
    # fit the whole drawing (stroke included) into the box, centred
    pad = WIDTH / 2
    xs = [p[0] for p in pts + tri]
    ys = [p[1] for p in pts + tri]
    lo_x, lo_y = min(xs) - pad, min(ys) - pad
    k = side / max(max(xs) + pad - lo_x, max(ys) + pad - lo_y)
    ox = x0 + (side - (max(xs) + pad - lo_x) * k) / 2
    oy = y0 + (side - (max(ys) + pad - lo_y) * k) / 2
    f = lambda p: (ox + (p[0] - lo_x) * k, oy + (p[1] - lo_y) * k)  # noqa: E731
    return [f(p) for p in pts], [f(p) for p in tri], WIDTH * k


def draw(size: int, *, box, rounded: bool, color: str) -> Image.Image:
    big = size * SCALE
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if rounded:
        d.rounded_rectangle([0, 0, big - 1, big - 1], radius=int(big * 0.22), fill=color)
    else:
        d.rectangle([0, 0, big, big], fill=color)
    pts, tri, w = shapes(box)
    px = lambda p: (p[0] * big, p[1] * big)  # noqa: E731
    lw = int(w * big)
    d.line([px(p) for p in pts], fill="white", width=lw, joint="curve")
    r = lw / 2
    x, y = px(pts[0])
    d.ellipse([x - r, y - r, x + r, y + r], fill="white")  # round start cap
    d.polygon([px(p) for p in tri], fill="white")
    return img.resize((size, size), Image.LANCZOS)


def inside_safe_zone(box, radius=0.4) -> bool:
    pts, tri, w = shapes(box)
    return all(math.hypot(x - 0.5, y - 0.5) + w / 2 <= radius for x, y in pts + tri)


NORMAL = (0.2, 0.2, 0.6)
MASKABLE = (0.25, 0.25, 0.5)


def main() -> int:
    color = accent()
    assert inside_safe_zone(MASKABLE), "maskable drawing leaves the 80% safe zone"
    OUT.mkdir(parents=True, exist_ok=True)
    out = {
        "icon-192.png": draw(192, box=NORMAL, rounded=True, color=color),
        "icon-512.png": draw(512, box=NORMAL, rounded=True, color=color),
        "icon-512-maskable.png": draw(512, box=MASKABLE, rounded=False, color=color),
        # iOS ignores transparency (shows black), so this one is opaque RGB
        "apple-touch-icon.png": draw(180, box=NORMAL, rounded=False, color=color).convert("RGB"),
    }
    for name, img in out.items():
        img.save(OUT / name, optimize=True)
        print(f"site/icons/{name} {img.size[0]}x{img.size[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
