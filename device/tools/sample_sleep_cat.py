# -*- coding: utf-8 -*-
"""睡眠小猫主题样张生成器（PC 端，2x 超采样抗锯齿，输出 240x240 PNG + 3秒动效帧）
风格：拟物柔和 + 黑底发光（延续产品黑底基因，但用面/体积感而非纯线条）
情绪：陪伴/治愈 —— 蜷睡的猫随呼吸起伏，月光，Zzz 飘散
"""
import math, os
from PIL import Image, ImageDraw, ImageFilter

W = H = 240
S = 3                      # 超采样倍率
OUT = 'out/samples/sleep_cat'
os.makedirs(OUT, exist_ok=True)

# 低饱和暖色系（治愈），配合少量冷色月光
CREAM = (255, 224, 186)    # 猫身暖奶油
CREAM_D = (214, 176, 138)  # 阴影
PINK = (255, 178, 178)     # 耳朵/鼻子
MOON = (198, 220, 255)     # 月光冷蓝
STAR = (255, 240, 200)


def render(t):
    """t: 0..1 动画相位（3秒循环）"""
    im = Image.new('RGB', (W * S, H * S), (4, 6, 14))
    d = ImageDraw.Draw(im)
    sc = lambda v: int(v * S)
    P = lambda x, y: (sc(x), sc(y))

    # 月光：柔和渐层圆（上方偏右）
    mx, my, mr = 178, 56, 30
    for i in range(6, 0, -1):
        r = mr + i * 9
        a = 1 - i / 7.0
        col = tuple(int(MOON[k] * a * 0.28) for k in range(3))
        d.ellipse([sc(mx - r), sc(my - r), sc(mx + r), sc(my + r)], fill=col)
    d.ellipse([sc(mx - mr), sc(my - mr), sc(mx + mr), sc(my + mr)], fill=MOON)
    # 月牙遮罩（用背景色盖一点，形成弯月）
    d.ellipse([sc(mx - mr + 11), sc(my - mr - 5), sc(mx + mr + 11), sc(my + mr - 5)], fill=(4, 6, 14))

    # 星星（静态 + 微闪）
    stars = [(38, 34), (62, 58), (112, 28), (208, 96), (28, 108), (150, 40)]
    for i, (sx, sy) in enumerate(stars):
        tw = 0.55 + 0.45 * math.sin(t * 2 * math.pi + i)
        col = tuple(int(STAR[k] * tw) for k in range(3))
        d.ellipse([sc(sx - 1.5), sc(sy - 1.5), sc(sx + 1.5), sc(sy + 1.5)], fill=col)

    # 软垫/窝：底部暖色椭圆渐变
    for i in range(5, 0, -1):
        ry = 22 + i * 7
        col = tuple(int(CREAM_D[k] * (0.10 + (5 - i) * 0.025)) for k in range(3))
        d.ellipse([sc(40 - i * 6), sc(196 - ry), sc(200 + i * 6), sc(196 + ry)], fill=col)
    d.ellipse([sc(44), sc(184), sc(196), sc(212)], fill=tuple(int(c * 0.22) for c in CREAM_D))

    # 猫：蜷睡的团子，呼吸起伏（scale 随 t 微变）
    breath = math.sin(t * 2 * math.pi)
    cx, cy = 120, 160 + breath * 2.5
    rx, ry = 62 + breath * 2.5, 40 + breath * 1.5

    # 身体（大椭圆）
    d.ellipse([sc(cx - rx), sc(cy - ry), sc(cx + rx), sc(cy + ry)], fill=CREAM)
    # 身体下缘阴影
    d.ellipse([sc(cx - rx + 8), sc(cy + ry - 16), sc(cx + rx - 8), sc(cy + ry)], fill=CREAM_D)

    # 头（偏左，搭在前爪上）
    hx, hy = cx - 38, cy - 8
    hr = 27
    d.ellipse([sc(hx - hr), sc(hy - hr), sc(hx + hr), sc(hy + hr)], fill=CREAM)

    # 耳朵（三角）
    for ex in (hx - 16, hx + 16):
        d.polygon([P(ex - 9, hy - 18), P(ex + 9, hy - 18), P(ex, hy - 37)], fill=CREAM)
        d.polygon([P(ex - 5, hy - 20), P(ex + 5, hy - 20), P(ex, hy - 32)], fill=PINK)

    # 闭眼（两条弯弧，睡觉）
    for ex in (hx - 10, hx + 10):
        d.arc([sc(ex - 7), sc(hy - 5), sc(ex + 7), sc(hy + 5)], 15, 165, fill=(70, 52, 48), width=max(1, sc(1.2)))
    # 鼻子 + 嘴
    d.ellipse([sc(hx - 2), sc(hy + 4), sc(hx + 2), sc(hy + 7)], fill=PINK)
    d.arc([sc(hx - 6), sc(hy + 5), sc(hx - 1), sc(hy + 10)], 0, 120, fill=(90, 66, 60), width=max(1, sc(0.9)))
    d.arc([sc(hx + 1), sc(hy + 5), sc(hx + 6), sc(hy + 10)], 60, 180, fill=(90, 66, 60), width=max(1, sc(0.9)))
    # 胡须
    for side in (-1, 1):
        for k in (-1, 0, 1):
            d.line([P(hx + side * 4, hy + 6 + k * 3), P(hx + side * 22, hy + 4 + k * 6)], fill=(150, 120, 110), width=max(1, sc(0.6)))

    # 尾巴（卷在身前）
    d.arc([sc(cx + 20), sc(cy + 2), sc(cx + 62), sc(cy + 34)], 200, 20, fill=CREAM_D, width=max(1, sc(6)))

    # Zzz 飘散（随 t 上飘淡入淡出）
    for i in range(3):
        p = (t * 1.3 + i * 0.33) % 1.0
        zx = hx + 26 + p * 20
        zy = hy - 30 - p * 46
        fade = 1 - p
        zc = tuple(int(MOON[k] * fade) for k in range(3))
        zs = 5 + i * 2
        d.line([P(zx - zs, zy - zs), P(zx + zs, zy - zs), P(zx - zs, zy + zs), P(zx + zs, zy + zs)],
               fill=zc, width=max(1, sc(1.3)))

    # 降采样
    im = im.resize((W, H), Image.LANCZOS)
    # 轻微柔光（发光物件质感）
    glow = im.filter(ImageFilter.GaussianBlur(2.2))
    im = Image.blend(im, glow, 0.18)
    return im


if __name__ == '__main__':
    render(0).save(os.path.join(OUT, 'still.png'))
    frames = [render(i / 24.0) for i in range(24)]
    frames[0].save(os.path.join(OUT, 'anim.gif'), save_all=True,
                   append_images=frames[1:], duration=125, loop=0)
    # 三帧对比供检视
    sheet = Image.new('RGB', (W * 3, H))
    for i, k in enumerate((0, 8, 16)):
        sheet.paste(frames[k], (i * W, 0))
    sheet.save(os.path.join(OUT, 'frames_sheet.png'))
    print('saved', OUT)
