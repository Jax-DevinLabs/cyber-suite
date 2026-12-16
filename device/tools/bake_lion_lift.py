# -*- coding: utf-8 -*-
"""烘焙舞狮「托举起来」帧序列 —— 整只上扬斜线（大小不变，不压缩）
源：device/docs/ref/sprites_cny/lion_a/b/c.png（头左尾右）
依据：南狮「坐头/上腿」——狮尾地面扎马步托举狮头舞者至头顶，
      狮身前高后低成上扬斜线，头抬高约一个身位，整只尺寸不变。
做法：逐列垂直平移（前端抬得多、尾端钉地），列内像素整块搬移绝不重采样压缩；
      画布加高到 111×150 容纳抬起的头，脚底对齐画布底 → blit 脚仍踩基线。
输出：lion_{a,b,c}_lift{1,2,3}.bin (111×150, RGB565 大端, 黑=透明)
"""
import os
from PIL import Image

SRC = 'device/docs/ref/sprites_cny'
DST = 'device/firmware/themes/fireworks'
W, H0 = 111, 96
CH = 150           # 加高画布容纳抬起的头
CANVAS_Y = CH - H0  # 原图贴在画布底部（脚底对齐画布底）
AMPS = (36, 48, 60)  # 头端上移像素（尾端恒 0）


def bake(name, amp, tag):
    im = Image.open(os.path.join(SRC, name + '.png')).convert('RGBA')
    if im.size != (W, H0):
        im = im.resize((W, H0), Image.LANCZOS)
    canvas = Image.new('RGBA', (W, CH), (0, 0, 0, 0))
    canvas.paste(im, (0, CANVAS_Y))
    b = canvas.load()
    out = Image.new('RGBA', (W, CH), (0, 0, 0, 0))
    o = out.load()
    for x in range(W):
        u = (W - 1 - x) / float(W - 1)   # 头=1 尾=0
        dy = -int(round(amp * u))        # 上移
        for y in range(CH):
            yy = y - dy                  # 源 y
            if 0 <= yy < CH:
                o[x, y] = b[x, yy]
    raw = bytearray()
    for (r, g, bl, _a) in out.getdata():
        v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (bl >> 3)
        raw += bytes([v >> 8, v & 0xFF])
    path = os.path.join(DST, '%s_lift%d.bin' % (name, tag))
    open(path, 'wb').write(raw)
    return path


for name in ('lion_a', 'lion_b', 'lion_c'):
    for i, amp in enumerate(AMPS, 1):
        p = bake(name, amp, i)
        print('baked', os.path.basename(p), 'amp', amp)
