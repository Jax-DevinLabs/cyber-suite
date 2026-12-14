# -*- coding: utf-8 -*-
# core/gen_sprite.py —— 渲染 ImageGen 生成的 RGB565A 精灵
#
# 与 projector.py 并列：projector 画字符点阵，这个画真彩像素。
# 精灵来自 device/tools/build_sprites.py（ImageGen → RGB565A）

def draw(cv, sprites, name, cx, cy, flip=False, scale=1.0, alpha_cut=1):
    """把生成精灵画到画布。
    cx,cy: 精灵中心；scale: 1=原始尺寸
    """
    sp = sprites.get(name)
    if sp is None:
        return
    w, h = sp["w"], sp["h"]
    px = sp["px"]
    al = sp["a"]
    x0 = int(cx - w * scale / 2)
    y0 = int(cy - h * scale / 2)
    iw = max(1, int(round(scale)))

    for y in range(h):
        py = y0 + y * iw
        if py < 0 or py >= cv.h:
            continue
        for x in range(w):
            i = y * w + x
            if al[i] < alpha_cut:
                continue
            sx = (w - 1 - x) if flip else x
            for dy in range(iw):
                yy = py + dy
                if yy >= cv.h:
                    break
                xx = x0 + sx * iw
                for dx in range(iw):
                    if 0 <= xx + dx < cv.w:
                        cv.px(xx + dx, yy, px[i])
