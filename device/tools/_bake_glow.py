# -*- coding: utf-8 -*-
"""_bake_glow.py —— 神像贴身光晕蒙版（只神像、不含香炉）。
输入 static.bin（无光干净帧）→ 取神像区(y<175)轮廓 → 高斯距离场柔光 → glow.bin(RGB565,黑=无光)。
运行时引擎按连续 sin 强度把 glow.bin 加色到 fb（平滑呼吸，无 8 帧跳变）。
香炉区(y>=175)不产生光 → 老板要的"香炉不要光背景"。
"""
import os, cv2
import numpy as np

BASE = r'D:/projeck_work/cyber-suite/device/firmware/themes'
THEMES = ('dunhuang_shrine', 'taoist')
Y_CUT = 175          # 神像区下界（香炉在 y>=185）
GOLD = np.array([255, 215, 130], float)


def bake(theme):
    D = os.path.join(BASE, theme)
    a = np.frombuffer(open(D + '/static.bin', 'rb').read(), dtype='>u2').reshape(240, 240)
    rgb = np.zeros((240, 240, 3), np.uint8)
    rgb[:, :, 0] = ((a >> 11) & 31) * 255 // 31
    rgb[:, :, 1] = ((a >> 5) & 63) * 255 // 63
    rgb[:, :, 2] = (a & 31) * 255 // 31
    solid = (rgb.sum(2) > 25)

    # 只取神像区 mask
    mask = np.zeros((240, 240), np.uint8)
    mask[:Y_CUT] = solid[:Y_CUT].astype(np.uint8) * 255

    blur = cv2.GaussianBlur(mask, (0, 0), 5).astype(float) / 255.0
    halo = np.clip(blur - mask.astype(float) / 255.0, 0, 1)   # 只要轮廓外
    # 头部加权
    halo[:80] *= 1.3
    halo = np.clip(halo, 0, 1)

    glow = halo[..., None] * GOLD
    solid_dil = cv2.dilate(solid.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    glow[solid_dil] = 0      # 主体+2px 内绝不加光（保真：RGB565 舍入不留残留）
    glow[Y_CUT:] = 0         # 香炉区绝不加光
    g8 = glow.astype(np.uint8)
    v = (((g8[:, :, 0].astype(np.uint16) & 0xF8) << 8) |
         ((g8[:, :, 1].astype(np.uint16) & 0xFC) << 3) |
         (g8[:, :, 2].astype(np.uint16) >> 3))
    open(D + '/glow.bin', 'wb').write(v.astype('>u2').tobytes())
    print(theme, 'glow.bin', 240 * 240 * 2, 'bytes, lit px', int((v > 0).sum()))


for t in THEMES:
    bake(t)
