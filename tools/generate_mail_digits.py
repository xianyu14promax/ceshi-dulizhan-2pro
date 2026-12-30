"""生成验证码邮件用的多线描边数字 PNG（0-9）。

风格参考：黑白编辑设计里的平行线/轮廓线数字。做法是把圆角粗体数字栅格化后，
用连续腐蚀算出 7 层等距内轮廓，得到有设计感的条纹数字素材。
生成结果位于 static/images/mail-digits/0.png ... 9.png，供邮件以 CID 内嵌发送。
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

BASE_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = BASE_DIR / "static" / "images" / "mail-digits"

# 高分辨率画布（邮件里显示约 44x66 CSS 像素，按 6 倍超采样）
CANVAS_W, CANVAS_H = 300, 450
GLYPH_H = 350
SQUISH_X = 0.86        # 轻微收窄，接近参考图的修长比例
STEP = 8               # 每层轮廓向内收的像素
LINE_W = 4             # 线条宽度
RINGS = 7              # 平行线的层数
# PurrFeeder 品牌渐变：浅薄荷 → 青绿 → 荧光绿
GRADIENT_STOPS = [
    (0.00, (223, 255, 240)),  # #DFFFF0
    (0.38, (63, 224, 176)),   # #3FE0B0
    (0.78, (200, 255, 107)),  # #C8FF6B
    (1.00, (222, 255, 154)),  # #DEFF9A
]


def _gradient_rgb(w: int, h: int) -> Image.Image:
    row = Image.new("RGB", (1, h))
    px = row.load()
    for y in range(h):
        t = y / max(1, h - 1)
        for i in range(len(GRADIENT_STOPS) - 1):
            p0, c0 = GRADIENT_STOPS[i]
            p1, c1 = GRADIENT_STOPS[i + 1]
            if p0 <= t <= p1:
                k = (t - p0) / max(1e-6, p1 - p0)
                px[0, y] = tuple(round(c0[j] + (c1[j] - c0[j]) * k) for j in range(3))
                break
    return row.resize((w, h), Image.Resampling.BILINEAR)


def _erode(mask: Image.Image, steps: int) -> Image.Image:
    out = mask
    for _ in range(steps):
        out = out.filter(ImageFilter.MinFilter(3))
    return out


def make_digit(ch: str, font_path: str) -> Image.Image:
    # 以较大字号渲染并裁切到字形包围盒
    font = ImageFont.truetype(font_path, 700)
    tmp = Image.new("L", (900, 1000), 0)
    draw = ImageDraw.Draw(tmp)
    draw.text((120, 80), ch, font=font, fill=255)
    bbox = tmp.getbbox()
    glyph = tmp.crop(bbox)

    # 缩放到目标高度，再按比例横向收窄
    scale = GLYPH_H / glyph.height
    new_w = max(1, round(glyph.width * scale * SQUISH_X))
    glyph = glyph.resize((new_w, GLYPH_H), Image.Resampling.LANCZOS)
    glyph = glyph.point(lambda p: 255 if p >= 110 else 0)

    mask = Image.new("L", (CANVAS_W, CANVAS_H), 0)
    x = (CANVAS_W - glyph.width) // 2
    y = (CANVAS_H - glyph.height) // 2
    mask.paste(glyph, (x, y))

    from PIL import ImageChops

    # 从外向内画等距轮廓线：第 k 条线 = 字形向内偏移 k*STEP 后的边缘带
    rings = Image.new("L", (CANVAS_W, CANVAS_H), 0)
    for k in range(RINGS):
        outer = _erode(mask, k * STEP)
        inner = _erode(outer, LINE_W)
        band = ImageChops.subtract(outer, inner)
        rings = ImageChops.lighter(rings, band)

    # 品牌渐变线条 + 柔和青绿荧光，贴合深色卡片
    grad = _gradient_rgb(CANVAS_W, CANVAS_H).convert("RGBA")
    grad.putalpha(rings)
    glow_mask = rings.filter(ImageFilter.GaussianBlur(4.5)).point(lambda p: round(p * 0.42))
    glow = Image.new("RGBA", (CANVAS_W, CANVAS_H), (63, 224, 176, 0))
    glow.putalpha(glow_mask)
    return Image.alpha_composite(glow, grad)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    font_path = r"C:\Windows\Fonts\ARLRDBD.TTF"
    if not Path(font_path).exists():
        font_path = r"C:\Windows\Fonts\impact.ttf"
    for d in "0123456789":
        img = make_digit(d, font_path)
        img.save(OUT_DIR / f"{d}.png", optimize=True)
    # 额外生成一张 0-9 总览图方便检查
    cols, rows = 5, 2
    cell_w, cell_h = 160, 220
    sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (11, 27, 23))
    for i, d in enumerate("0123456789"):
        glyph = Image.open(OUT_DIR / f"{d}.png").resize((120, 180), Image.Resampling.LANCZOS)
        x = (i % cols) * cell_w + (cell_w - 120) // 2
        y = (i // cols) * cell_h + (cell_h - 180) // 2
        sheet.paste(glyph, (x, y), glyph)
    preview = BASE_DIR / "test-artifacts" / "mail-digits-preview.png"
    preview.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(preview, optimize=True)
    print("generated", OUT_DIR, "preview", preview)


if __name__ == "__main__":
    main()
