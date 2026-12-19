#!/usr/bin/env python3
"""앱 아이콘 생성: PWA(192/512/maskable/apple-touch) + Android mipmap/adaptive foreground."""
import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS_ICONS = os.path.join(ROOT, "docs", "icons")
RES = os.path.join(ROOT, "android-app", "app", "src", "main", "res")
FONT_PATH = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"
SS = 4  # supersampling

TOP = (59, 130, 246)      # #3B82F6
BOTTOM = (29, 78, 216)    # #1D4ED8
WHITE = (255, 255, 255)
ROSE = (255, 228, 230)    # #FFE4E6


def gradient(size):
    img = Image.new("RGB", (size, size), TOP)
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2.0 * (size - 1))
            px[x, y] = (
                int(TOP[0] + (BOTTOM[0] - TOP[0]) * t),
                int(TOP[1] + (BOTTOM[1] - TOP[1]) * t),
                int(TOP[2] + (BOTTOM[2] - TOP[2]) * t),
            )
    return img


def draw_glyphs(img, size, scale=1.0):
    """중앙에 'A'(흰색) + 'あ'(연분홍) 글리프를 그린다."""
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT_PATH, int(size * 0.40 * scale))
    a, b = "A", "あ"
    sw = max(2, int(size * 0.012 * scale))
    wa = d.textlength(a, font=font)
    wb = d.textlength(b, font=font)
    gap = size * 0.015 * scale
    total = wa + gap + wb
    x = (size - total) / 2.0
    # vertical centering using bbox of the pair
    bbox = d.textbbox((0, 0), a + b, font=font)
    y = (size - (bbox[3] - bbox[1])) / 2.0 - bbox[1]
    d.text((x, y), a, font=font, fill=WHITE, stroke_width=sw, stroke_fill=WHITE)
    d.text((x + wa + gap, y), b, font=font, fill=ROSE, stroke_width=sw, stroke_fill=ROSE)
    return img


def rounded_mask(size, radius, circle=False):
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    if circle:
        d.ellipse((0, 0, size - 1, size - 1), fill=255)
    else:
        d.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def make_icon(size, scale=1.0, mask=None, alpha_bg=False):
    big = gradient(size * SS) if not alpha_bg else Image.new("RGBA", (size * SS, size * SS), (0, 0, 0, 0))
    big = draw_glyphs(big, size * SS, scale).convert("RGBA")
    if mask is not None:
        m = mask.resize((size * SS, size * SS), Image.LANCZOS) if mask.size != (size * SS, size * SS) else mask
        big.putalpha(m)
    out = big.resize((size, size), Image.LANCZOS)
    if not alpha_bg and mask is None:
        out = out.convert("RGB")
    return out


def fill_icon(size, scale=1.0, circle=False):
    big = gradient(size * SS).convert("RGBA")
    big = draw_glyphs(big, size * SS, scale).convert("RGBA")
    mask = rounded_mask(size * SS, int(size * SS * (0.5 if circle else 0.22)), circle=circle)
    big.putalpha(mask)
    return big.resize((size, size), Image.LANCZOS)


def main():
    os.makedirs(DOCS_ICONS, exist_ok=True)
    # PWA/브라우저 아이콘 (full-bleed, 불투명)
    make_icon(192, 1.0).save(os.path.join(DOCS_ICONS, "icon-192.png"))
    make_icon(512, 1.0).save(os.path.join(DOCS_ICONS, "icon-512.png"))
    make_icon(512, 0.72).save(os.path.join(DOCS_ICONS, "icon-maskable-512.png"))
    make_icon(180, 1.0).save(os.path.join(DOCS_ICONS, "apple-touch-icon.png"))
    # 파비콘용 작은 아이콘
    make_icon(48, 1.0).save(os.path.join(DOCS_ICONS, "favicon-48.png"))

    # Android 레거시 런처 아이콘 (mipmap-*dpi)
    densities = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
    for dpi, sz in densities.items():
        out_dir = os.path.join(RES, "mipmap-" + dpi)
        os.makedirs(out_dir, exist_ok=True)
        fill_icon(sz, 1.0, circle=False).save(os.path.join(out_dir, "ic_launcher.png"))
        fill_icon(sz, 1.0, circle=True).save(os.path.join(out_dir, "ic_launcher_round.png"))

    # Android adaptive icon foreground (432x432, 투명 배경, 안전영역 안에 글리프)
    fg = make_icon(432, 0.62, alpha_bg=True)
    fg.save(os.path.join(RES, "drawable-nodpi", "ic_launcher_foreground.png"))
    print("icons written")


if __name__ == "__main__":
    main()
