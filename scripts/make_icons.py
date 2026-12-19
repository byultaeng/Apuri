#!/usr/bin/env python3
"""앱 아이콘 생성: scripts/icon_source.png(master) → PWA(192/512/maskable/apple-touch/favicon)
+ Android 레거시 mipmap(ic_launcher / ic_launcher_round) + 적응형 아이콘 foreground.

master는 흰 여백 없이 모서리까지 배경이 이어진 856x856 풀블리드 이미지다.
(원본 downloads/apuri_icon_2_minimal.png 에서 라운드 스퀘어 영역만 잘라내고 모서리 흰 여백을
 배경 그라데이션으로 확산 채움해 만든 것)
"""
import os
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MASTER = os.path.join(HERE, "icon_source.png")
DOCS_ICONS = os.path.join(ROOT, "docs", "icons")
RES = os.path.join(ROOT, "android-app", "app", "src", "main", "res")


def _resize(arr, size):
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8) if arr.dtype != np.uint8 else arr)
    return np.asarray(im.resize((size, size), Image.LANCZOS)).astype(float)


def diffuse_fill(img, known, iters_coarse=600, iters_fine=120):
    """known=True 픽셀을 경계 조건으로, 나머지를 라플라스 확산(harmonic)으로 채운다."""
    H, W, _ = img.shape
    out = img.copy()
    if known.all():
        return out
    # coarse solve
    f = 8
    h, w = H // f, W // f
    k_small = known[: h * f, : w * f].reshape(h, f, w, f).mean(axis=(1, 3))
    v_small = (img[: h * f, : w * f] * known[: h * f, : w * f, None]).reshape(h, f, w, f, 3).mean(axis=(1, 3)) / np.maximum(k_small, 1e-6)[..., None]
    fixed = k_small > 0.5
    cur = v_small.copy()
    mean_col = img[known].mean(axis=0)
    cur[~fixed] = mean_col
    for _ in range(iters_coarse):
        nb = np.zeros_like(cur)
        cnt = np.zeros((h, w))
        nb[1:] += cur[:-1]; cnt[1:] += 1
        nb[:-1] += cur[1:]; cnt[:-1] += 1
        nb[:, 1:] += cur[:, :-1]; cnt[:, 1:] += 1
        nb[:, :-1] += cur[:, 1:]; cnt[:, :-1] += 1
        avg = nb / cnt[..., None]
        cur[~fixed] = avg[~fixed]
    coarse_up = np.asarray(Image.fromarray(np.clip(cur, 0, 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)).astype(float)
    out[~known] = coarse_up[~known]
    for _ in range(iters_fine):
        nb = np.zeros_like(out)
        cnt = np.zeros((H, W))
        nb[1:] += out[:-1]; cnt[1:] += 1
        nb[:-1] += out[1:]; cnt[:-1] += 1
        nb[:, 1:] += out[:, :-1]; cnt[:, 1:] += 1
        nb[:, :-1] += out[:, 1:]; cnt[:, :-1] += 1
        avg = nb / cnt[..., None]
        out[~known] = avg[~known]
    return out


def embed(master, size, scale=1.0):
    """master를 size 캔버스 중앙에 scale 비율로 배치하고 바깥 영역을 배경색으로 확산 채움."""
    inner = max(1, int(round(size * scale)))
    art = _resize(master.astype(float), inner)
    canvas = np.zeros((size, size, 3), float)
    known = np.zeros((size, size), bool)
    off = (size - inner) // 2
    canvas[off:off + inner, off:off + inner] = art
    known[off:off + inner, off:off + inner] = True
    if scale >= 1.0:
        return art
    return diffuse_fill(canvas, known)


def rounded_mask(size, radius, circle=False):
    SS = 4
    mask = Image.new("L", (size * SS, size * SS), 0)
    d = ImageDraw.Draw(mask)
    if circle:
        d.ellipse((0, 0, size * SS - 1, size * SS - 1), fill=255)
    else:
        d.rounded_rectangle((0, 0, size * SS - 1, size * SS - 1), radius=radius * size * SS, fill=255)
    return mask.resize((size, size), Image.LANCZOS)


def to_img(arr):
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def main():
    master = Image.open(MASTER).convert("RGB")
    master = np.asarray(master)
    os.makedirs(DOCS_ICONS, exist_ok=True)

    # PWA/브라우저 아이콘 (풀블리드, 불투명)
    to_img(embed(master, 192, 1.0)).save(os.path.join(DOCS_ICONS, "icon-192.png"))
    to_img(embed(master, 512, 1.0)).save(os.path.join(DOCS_ICONS, "icon-512.png"))
    # maskable: 안전 영역(가운데 80% 원) 안에 로고가 들어오도록 0.78배 + 배경 확장
    to_img(embed(master, 512, 0.78)).save(os.path.join(DOCS_ICONS, "icon-maskable-512.png"))
    to_img(embed(master, 180, 1.0)).save(os.path.join(DOCS_ICONS, "apple-touch-icon.png"))
    to_img(embed(master, 48, 1.0)).save(os.path.join(DOCS_ICONS, "favicon-48.png"))

    # Android 레거시 런처 아이콘 (mipmap-*dpi)
    densities = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
    for dpi, sz in densities.items():
        out_dir = os.path.join(RES, "mipmap-" + dpi)
        os.makedirs(out_dir, exist_ok=True)
        # 라운드 스퀘어 (모서리 둥글게, 바깥 투명)
        full = to_img(embed(master, sz, 1.0)).convert("RGBA")
        full.putalpha(rounded_mask(sz, 0.22, circle=False))
        full.save(os.path.join(out_dir, "ic_launcher.png"))
        # 원형 (로고가 원 밖으로 잘리지 않게 0.92배)
        rnd = to_img(embed(master, sz, 0.92)).convert("RGBA")
        rnd.putalpha(rounded_mask(sz, 0.5, circle=True))
        rnd.save(os.path.join(out_dir, "ic_launcher_round.png"))

    # Android 적응형 아이콘 foreground (432x432 = 108dp xxxhdpi 풀블리드)
    # 런처가 가운데 72dp만 보여주므로 로고가 안전 영역(가운데 66dp 원) 안에 오도록 0.60배.
    fg = to_img(embed(master, 432, 0.60)).convert("RGBA")
    fg.save(os.path.join(RES, "drawable-nodpi", "ic_launcher_foreground.png"))
    print("icons written")


if __name__ == "__main__":
    main()
