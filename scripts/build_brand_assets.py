#!/usr/bin/env python3
"""Generate Proposal A brand OG cover (1200x630 JPG) & favicons cleanly with Pillow."""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


REPO_ROOT = Path(__file__).resolve().parent.parent
STATIC = REPO_ROOT / "static"


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for c in candidates:
        if Path(c).is_file():
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def build_og_cover(out_jpg: Path) -> None:
    w, h = 1200, 630
    bg = (245, 246, 248)
    panel = (252, 253, 254)
    ink = (31, 35, 44)
    muted = (92, 98, 112)
    hairline = (212, 216, 224)
    crimson = (214, 51, 86)  # Viewer-left channel
    azure = (36, 134, 214)   # Viewer-right channel

    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)

    # Architectural grid & Akihabara OST Obi left/right dual-channel stripes
    draw.rectangle([0, 0, 18, h], fill=crimson)
    draw.rectangle([w - 18, 0, w, h], fill=azure)
    draw.rectangle([58, 48, w - 58, h - 48], fill=panel, outline=hairline, width=2)
    draw.line([58, 128, w - 58, 128], fill=ink, width=2)

    f_tag = _load_font(22, bold=True)
    f_h1 = _load_font(62, bold=True)
    f_sub = _load_font(28, bold=False)
    f_meta = _load_font(22, bold=False)

    draw.text((92, 74), "PURPLE MAPLE  //  OPEN-SOURCE ANIME GAME BGM  //  -16 LUFS", fill=muted, font=f_tag)
    draw.text((92, 168), "Seamless Loop Game BGM", fill=ink, font=f_h1)
    draw.text((92, 248), "30 Free Anime OGG Tracks  |  CC0 1.0 & CC BY 4.0  |  maple-looper CLI", fill=muted, font=f_sub)

    # Dual-channel crimson/azure studio waveform monitor
    base_y = 420
    n_bars = 76
    left_x = 92
    span = w - 184
    step = span / n_bars
    for i in range(n_bars):
        frac = i / n_bars
        amp = 22 + 56 * abs(math.sin(i * 0.27)) * (0.65 + 0.35 * math.cos(i * 0.11))
        x0 = int(left_x + i * step)
        x1 = int(x0 + step * 0.62)
        col = crimson if frac < 0.48 else azure
        draw.rectangle([x0, int(base_y - amp), x1, int(base_y + amp)], fill=col)

    # Center playhead
    mid_x = int(left_x + span * 0.48)
    draw.line([mid_x, base_y - 86, mid_x, base_y + 86], fill=ink, width=3)

    draw.line([58, 524, w - 58, 524], fill=hairline, width=2)
    draw.text((92, 540), "bgm.ai-purplemaple.com   |   Unity · Godot 4 · RPG Maker · Ren'Py · HTML5", fill=ink, font=f_meta)

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_jpg, format="JPEG", quality=92, optimize=True)


def build_favicons(static_dir: Path) -> None:
    crimson = (214, 51, 86)
    azure = (36, 134, 214)
    ink = (31, 35, 44)
    paper = (245, 246, 248)

    def _make(size: int) -> Image.Image:
        im = Image.new("RGBA", (size, size), paper + (255,))
        d = ImageDraw.Draw(im)
        pad = max(2, size // 8)
        bw = max(2, size // 6)
        d.rectangle([pad, pad, size - pad, size - pad], outline=ink, width=max(1, size // 24))
        # Left crimson bar + right azure bar + center play triangle
        d.rectangle([int(size * 0.24), int(size * 0.24), int(size * 0.24 + bw), int(size * 0.76)], fill=crimson)
        d.rectangle([int(size * 0.76 - bw), int(size * 0.24), int(size * 0.76), int(size * 0.76)], fill=azure)
        return im

    _make(48).save(static_dir / "favicon-48x48.png")
    _make(192).save(static_dir / "favicon-192x192.png")
    _make(180).save(static_dir / "apple-touch-icon.png")
    _make(48).save(static_dir / "favicon.ico", format="ICO", sizes=[(48, 48), (32, 32), (16, 16)])

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" fill="#f5f6f8"/>'
        '<rect x="6" y="6" width="52" height="52" fill="none" stroke="#1f232c" stroke-width="3"/>'
        '<rect x="16" y="16" width="11" height="32" fill="#d63356"/>'
        '<rect x="37" y="16" width="11" height="32" fill="#2486d6"/>'
        "</svg>\n"
    )
    (static_dir / "favicon.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    build_og_cover(STATIC / "assets" / "og-cover.jpg")
    build_favicons(STATIC)
    print("[build_brand_assets] Generated og-cover.jpg and favicon bundle.")
