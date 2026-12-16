# -*- coding: utf-8 -*-
"""烘焙舞狮「前头翘起、后身不动」帧序列
源：device/docs/ref/sprites_cny/lion_a/b/c.png（头左尾右，111×96）
做法：按列映射 dy = -AMP · ((w-1-x)/(w-1))^1.6 · sin(phase)，
      左端(头)x=0 位移最大，右端(尾)x=w-1 钉死；黑=透明。
输出：device/firmware/themes/fireworks/lion_{a,b,c}_lift{1,2,3}.bin（3 档翘头）
"""
import os
from PIL import Image

SRC = 'device/docs/ref/sprites_cny'
DST = 'device/firmware/themes/fireworks'
W, H = 111, 96
AMPS = (8, 16, 24)   # 头部最高抬起 8/16/24px（尾部恒 0）

def bake(name, amp, tag):
    im = Image.open(os.path.join(SRC, name + '.png')).convert('RGB')
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    src = im.load()
    out = Image.new('RGB', (W, H), (0, 0, 0))
    dst = out.load()
    for x in range(W):
        u = (W - 1 - x) / float(W - 1)      # 头=u1 尾=u0
        dy = -int(amp * (u ** 1.6))
        for y in range(H):
            yy = y + dy
            if 0 <= yy < H:
                dst[x, yy] = src[x, y]
    raw = bytearray()
    for (r, g, b) in out.getdata():
        v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
        raw += bytes([v >> 8, v & 0xFF])
    path = os.path.join(DST, '%s_lift%d.bin' % (name, tag))
    open(path, 'wb').write(raw)
    return path

for name in ('lion_a', 'lion_b', 'lion_c'):
    for i, amp in enumerate(AMPS, 1):
        p = bake(name, amp, i)
        print('baked', p)
