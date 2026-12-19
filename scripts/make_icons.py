#!/usr/bin/env python3
"""Apuri 앱 아이콘 생성: scripts/icon_source.png (master 856x856) →
PWA(192/512/maskable/apple-touch/favicon) + Android 레거시 mipmap(ic_launcher / ic_launcher_round)
+ Android 적응형 아이콘 foreground(432x432).

master의 구성
-------------
- 배경: 깔끔한 다크 네이비 → 인디고 대각선 그라데이션(네 모서리 색의 쌍선형 보간).
  원본 시안(downloads/apuri_icon_2_minimal.png) 가장자리의 밝은 림/라운드 사각형 테두리와
  흰 여백은 모두 제거하고, 심볼 뒤쪽 배경색만 새로 만든 풀블리드 그라데이션이다.
- 전경: 원본 시안에서 책 + A + あ 심볼(글로우 포함)만 추출해 채도·밝기를 살짝 올린
  가산광 레이어(RGB). master = 배경 + 심볼 레이어.

배경은 master의 네 모서리 픽셀 색으로 정확히 복원되므로(쌍선형 보간),
master - 배경 = 심볼 레이어를 얻어 어떤 크기로도 배경 위에 바로 합성할 수 있다.
축소 배치(마스커블/적응형)에서는 배경을 캔버스 전체에 그대로 깔고 심볼 레이어만 축소해
중앙에 얹으므로 경계 이음새나 안쪽 라운드 사각형 테두리 흔적이 생기지 않는다.
"""
import os
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MASTER = os.path.join(HERE, "icon_source.png")
DOCS_ICONS = os.path.join(ROOT, "docs", "icons")
RES = os.path.join(ROOT, "android-app", "app", "src", "main", "res")

# 적응형 아이콘: 가운데 72dp(288px)만 보이므로, 심볼 레이어를 432px 캔버스의 0.70배로 배치한다.
# → 심볼이 보이는 창(288px)의 약 76%를 차지하고, 안전 영역(66dp 원) 안에 들어온다.
ADAPTIVE_SCALE = 0.70
# maskable(PWA): 안전 영역(가운데 80% 원) 안에 심볼이 들어오도록 0.80배.
MASKABLE_SCALE = 0.80
# 원형 레거시 아이콘: 원 밖으로 잘리지 않게 0.92배.
ROUND_SCALE = 0.92


def bilinear_bg(size, corners):
    """네 모서리 색(TL, TR, BL, BR)의 쌍선형 그라데이션 배경(size x size)."""
    tl, tr, bl, br = [np.asarray(c, float) for c in corners]
    u = np.linspace(0.0, 1.0, size)[None, :, None]
    v = np.linspace(0.0, 1.0, size)[:, None, None]
    top = tl * (1 - u) + tr * u
    bottom = bl * (1 - u) + br * u
    return top * (1 - v) + bottom * v


def load_master():
    """master에서 배경(모서리 쌍선형 그라데이션)을 분리해 심볼 레이어와 모서리 색을 반환."""
    arr = np.asarray(Image.open(MASTER).convert("RGB")).astype(float)
    h, w, _ = arr.shape
    corners = [arr[0, 0], arr[0, -1], arr[-1, 0], arr[-1, -1]]
    bg = bilinear_bg(h, corners) if h == w else None
    if bg is None:
        raise SystemExit("master must be square")
    layer = np.clip(arr - bg, 0.0, None)
    return layer, corners


def resize_layer(layer, size):
    im = Image.fromarray(np.clip(layer, 0, 255).astype(np.uint8))
    out = np.asarray(im.resize((size, size), Image.LANCZOS)).astype(float)
    return np.clip(out, 0.0, None)


def render(layer, corners, size, scale=1.0):
    """size x size 캔버스: 배경 그라데이션(캔버스 전체) + 심볼 레이어(scale 배, 중앙 정렬)."""
    canvas = bilinear_bg(size, corners)
    inner = max(1, int(round(size * scale)))
    sym = resize_layer(layer, inner)
    off = (size - inner) // 2
    canvas[off:off + inner, off:off + inner] += sym
    return np.clip(np.rint(canvas), 0, 255).astype(np.uint8)


def rounded_mask(size, radius, circle=False):
    SS = 4
    mask = Image.new("L", (size * SS, size * SS), 0)
    d = ImageDraw.Draw(mask)
    if circle:
        d.ellipse((0, 0, size * SS - 1, size * SS - 1), fill=255)
    else:
        d.rounded_rectangle((0, 0, size * SS - 1, size * SS - 1), radius=radius * size * SS, fill=255)
    return mask.resize((size, size), Image.LANCZOS)


def main():
    layer, corners = load_master()
    os.makedirs(DOCS_ICONS, exist_ok=True)

    # PWA/브라우저 아이콘 (풀블리드, 불투명)
    Image.fromarray(render(layer, corners, 192, 1.0)).save(os.path.join(DOCS_ICONS, "icon-192.png"))
    Image.fromarray(render(layer, corners, 512, 1.0)).save(os.path.join(DOCS_ICONS, "icon-512.png"))
    Image.fromarray(render(layer, corners, 512, MASKABLE_SCALE)).save(os.path.join(DOCS_ICONS, "icon-maskable-512.png"))
    Image.fromarray(render(layer, corners, 180, 1.0)).save(os.path.join(DOCS_ICONS, "apple-touch-icon.png"))
    Image.fromarray(render(layer, corners, 48, 1.0)).save(os.path.join(DOCS_ICONS, "favicon-48.png"))

    # Android 레거시 런처 아이콘 (mipmap-*dpi)
    densities = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
    for dpi, sz in densities.items():
        out_dir = os.path.join(RES, "mipmap-" + dpi)
        os.makedirs(out_dir, exist_ok=True)
        # 라운드 스퀘어 (모서리 둥글게, 바깥 투명)
        full = Image.fromarray(render(layer, corners, sz, 1.0)).convert("RGBA")
        full.putalpha(rounded_mask(sz, 0.22, circle=False))
        full.save(os.path.join(out_dir, "ic_launcher.png"))
        # 원형 (로고가 원 밖으로 잘리지 않게 0.92배)
        rnd = Image.fromarray(render(layer, corners, sz, ROUND_SCALE)).convert("RGBA")
        rnd.putalpha(rounded_mask(sz, 0.5, circle=True))
        rnd.save(os.path.join(out_dir, "ic_launcher_round.png"))

    # Android 적응형 아이콘 foreground (432x432 = 108dp xxxhdpi 풀블리드)
    # 런처가 가운데 72dp만 보여주므로 심볼 레이어를 0.70배로 키워 시원하게 채운다.
    fg = Image.fromarray(render(layer, corners, 432, ADAPTIVE_SCALE)).convert("RGBA")
    fg.save(os.path.join(RES, "drawable-nodpi", "ic_launcher_foreground.png"))
    print("icons written")


if __name__ == "__main__":
    main()
