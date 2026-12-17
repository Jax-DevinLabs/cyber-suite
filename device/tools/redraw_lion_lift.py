# -*- coding: utf-8 -*-
"""手工重绘「托举站立」精灵 —— 分段弧线几何重绘（等效手工，像素级保身份）
母版：device/docs/ref/sprites_cny/lion_a.png（唯一身份+风格来源，绝不混 AI 帧）
姿态蓝图：AI 参考给出的「头昂起 + 前腿收起 + 身后仰成弧 + 尾钉地」
做法：全图 inverse mapping，逐列旋转角从头 -θ 渐变到尾 0°，形成弧线；
      局部刚体旋转 → 像素不变形、不缩小、狮头/霓虹描边 100% 保留；
      画布 111×150 容纳抬起的头，脚底锚在画布底 → blit 仍踩基线。
输出：lion_{a,b,c}_lift{1,2,3}.bin（111×150 RGB565 大端，黑=透明）
"""
import os
import numpy as np
from PIL import Image

SRC = 'device/docs/ref/sprites_cny'
DST = 'device/firmware/themes/fireworks'
W, H0 = 111, 96
CH = 150
CY = CH - H0                 # 原图贴画布底部（脚底对齐）
AX, AY = 78, CY + 68         # 旋转锚点：狮身偏后（前半昂起、后腿基本钉地）
# 三档：最大头部旋转角(度, 正=头昂起朝右上) + 头端上移量(px)
STAGES = ((12, 18), (20, 30), (28, 42))


def load(name):
    im = Image.open(os.path.join(SRC, name + '.png')).convert('RGB')
    if im.size != (W, H0):
        im = im.resize((W, H0), Image.LANCZOS)
    S = np.zeros((CH, W, 3), dtype=np.uint8)
    S[CY:CY + H0, :, :] = np.array(im)
    return S


def warp(S, theta_deg, amp):
    out = np.zeros_like(S)
    th_max = np.radians(theta_deg)
    # 预计算每列的角度和位移
    cols = []
    for X in range(W):
        u = (W - 1 - X) / float(W - 1)          # 头=1 尾=0
        s = u * u * (3.0 - 2.0 * u)             # smoothstep
        th = th_max * s
        dy = -amp * (u ** 1.25)
        ct, st = np.cos(-th), np.sin(-th)
        cols.append((dy, ct, st))
    for X in range(W):
        dy, ct, st = cols[X]
        for Y in range(CH):
            ry0 = Y - dy                        # 撤销上移
            dx = X - AX
            dyy = ry0 - AY
            sx = AX + dx * ct - dyy * st        # 反向旋转到源坐标
            sy = AY + dx * st + dyy * ct
            xi = int(round(sx)); yi = int(round(sy))
            if 0 <= xi < W and 0 <= yi < CH:
                out[Y, X] = S[yi, xi]
    return out


def save_bin(arr, path):
    raw = bytearray()
    for y in range(CH):
        for x in range(W):
            r, g, b = int(arr[y, x, 0]), int(arr[y, x, 1]), int(arr[y, x, 2])
            v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
            raw += bytes([v >> 8, v & 0xFF])
    open(path, 'wb').write(raw)


if __name__ == '__main__':
    preview = None
    for name in ('lion_a', 'lion_b', 'lion_c'):
        S = load(name)
        for i, (ang, amp) in enumerate(STAGES, 1):
            out = warp(S, ang, amp)
            p = os.path.join(DST, '%s_lift%d.bin' % (name, i))
            save_bin(out, p)
            print('baked', os.path.basename(p), 'ang', ang, 'amp', amp)
            if name == 'lion_a' and i == 2:
                preview = out
    if preview is not None:
        Image.fromarray(preview).resize((333, 450)).save('out/artist/hand_lift_stage2.png')
        print('preview saved')
