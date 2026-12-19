# -*- coding: utf-8 -*-
"""像素游戏机主题样张生成器（PC端）
风格：复古暖光 + 像素艺术（低分辨率网格 + 有限色板 + 扫描线）
情绪：怀旧/掌控仪式感 —— 掌机里贪吃蛇在跑，按钮可交互
"""
import os
from PIL import Image, ImageDraw

W = H = 240
OUT = 'out/samples/pixel_game'
os.makedirs(OUT, exist_ok=True)

# 复古有限色板（暖色为主）
INK = (18, 14, 20)          # 机身暗
BODY = (214, 178, 128)      # 机身暖米
BODY_D = (150, 118, 84)
SCR_BG = (12, 24, 18)       # 屏幕深绿（老LCD）
PIXEL = (126, 220, 128)     # 像素绿
PIXEL_D = (58, 140, 78)
FOOD = (240, 130, 110)
BTN = (180, 92, 92)
LBL = (240, 226, 200)


def render(step):
    im = Image.new('RGB', (W, H), (5, 6, 10))
    d = ImageDraw.Draw(im)

    # 机身（圆角矩形，暖色）
    d.rounded_rectangle([18, 28, 222, 224], radius=26, fill=BODY_D)
    d.rounded_rectangle([22, 24, 218, 218], radius=24, fill=BODY)
    # 高光边
    d.rounded_rectangle([26, 28, 214, 210], radius=20, outline=(240, 208, 165), width=2)

    # 屏幕边框（暗）
    d.rounded_rectangle([42, 44, 198, 152], radius=8, fill=INK)
    # 屏幕（老LCD 绿）
    sx0, sy0, sx1, sy1 = 50, 52, 190, 144
    d.rectangle([sx0, sy0, sx1, sy1], fill=SCR_BG)
    # 扫描线
    for y in range(sy0, sy1, 3):
        d.line([(sx0, y), (sx1, y)], fill=(10, 20, 15), width=1)

    # 贪吃蛇：8px 网格
    cell = 8
    gw, gh = (sx1 - sx0) // cell, (sy1 - sy0) // cell
    def cellxy(gx, gy):
        return (sx0 + gx * cell, sy0 + gy * cell)

    # 蛇身（随 step 移动的固定路线）
    snake = [
        (4, 5), (5, 5), (6, 5), (7, 5), (8, 5), (9, 5),
        (10, 5), (11, 5), (12, 5),
    ]
    head = ((4 + step) % (gw - 3)) + 1
    snake = [(head + i, 5) for i in range(9)]
    for i, (gx, gy) in enumerate(snake):
        if 0 <= gx < gw and 0 <= gy < gh:
            x, y = cellxy(gx, gy)
            col = PIXEL if i < len(snake) - 2 else PIXEL_D
            d.rectangle([x, y, x + cell - 2, y + cell - 2], fill=col)

    # 食物
    fx, fy = cellxy(head + 6 if head + 6 < gw else 2, 9)
    d.rectangle([fx, fy, fx + cell - 2, fy + cell - 2], fill=FOOD)

    # 分数
    d.text([sx0 + 4, sy0 + 2], 'SCORE %03d' % (step * 10), fill=PIXEL)

    # D-pad（十字键）
    cx, cy = 68, 182
    d.rectangle([cx - 8, cy - 24, cx + 8, cy + 24], fill=INK)
    d.rectangle([cx - 24, cy - 8, cx + 24, cy + 8], fill=INK)
    d.rectangle([cx - 6, cy - 6, cx + 6, cy + 6], fill=BODY_D)

    # A/B 按钮
    for bx, by, lab in ((166, 176, 'B'), (190, 190, 'A')):
        d.ellipse([bx - 14, by - 14, bx + 14, by + 14], fill=BTN)
        d.ellipse([bx - 11, by - 11, bx + 11, by + 11], outline=(230, 150, 150), width=1)
        d.text([bx - 3, by - 6], lab, fill=LBL)

    # 品牌条
    d.text([104, 200], 'PIXEL-01', fill=BODY_D)

    return im


if __name__ == '__main__':
    render(0).save(os.path.join(OUT, 'still.png'))
    frames = [render(i % 12) for i in range(24)]
    frames[0].save(os.path.join(OUT, 'anim.gif'), save_all=True,
                   append_images=frames[1:], duration=125, loop=0)
    sheet = Image.new('RGB', (W * 3, H))
    for i, k in enumerate((0, 5, 10)):
        sheet.paste(frames[k], (i * W, 0))
    sheet.save(os.path.join(OUT, 'frames_sheet.png'))
    print('saved', OUT)
